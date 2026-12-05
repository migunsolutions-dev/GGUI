"""1D→2D and 2D→3D remap comparison at the same physical time."""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Tuple

import numpy as np

from generator_2d import WEDGE_HALF_ANGLE_DEG
from output_options import REMAP_2D_FILENAME
from validation.metrics import (
    is_finite_number,
    max_absolute_error,
    max_meaningful_relative_error,
    mean_absolute_error,
    rms_error,
)
from validation.remap_timing import (
    RemapTiming,
    build_remap_timing,
    physical_times_synchronized,
    remap_timing_from_mapping,
)
from validation.spatial import (
    first_initialized_time,
    parse_remap2d_ggui,
    physical_radius_from_centre,
    read_1d_profile,
    read_cell_centres,
    read_vol_field,
    spherical_radii,
)

REMAP_FIELDS = ("p", "rho", "U", "T", "alpha.c4")


@dataclass(frozen=True)
class ProfileCompare:
    field: str
    r: Tuple[float, ...]
    source: Tuple[float, ...]
    target: Tuple[float, ...]
    abs_diff: Tuple[float, ...]
    rel_diff: Tuple[Optional[float], ...]
    source_time: Optional[float]
    target_time: Optional[float]
    delta_t: Optional[float]
    synchronized: bool
    interval: Tuple[float, float]
    rms: Optional[float]
    mae: Optional[float]
    max_abs: Optional[float]
    max_rel: Optional[float]
    shock_source: Optional[float]
    shock_target: Optional[float]
    peak_source: Optional[float]
    peak_target: Optional[float]
    peak_r_source: Optional[float]
    peak_r_target: Optional[float]
    source_physical_time: Optional[float]
    target_physical_time: Optional[float]
    physical_time_offset: Optional[float]
    message: str = ""
    correspondence: str = ""
    n_pairs: int = 0
    remap_radius_m: Optional[float] = None
    sorted_in_r: bool = True
    field_unit: str = ""


@dataclass(frozen=True)
class ConservationCompare:
    quantity: str
    source: Optional[float]
    target: Optional[float]
    difference: Optional[float]
    relative: Optional[float]
    geometry: str
    message: str = ""


def _read_json_dict(path: str) -> Dict:
    try:
        with open(path, encoding="utf-8") as handle:
            payload = json.loads(handle.read())
    except (OSError, json.JSONDecodeError, TypeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _is_specific_mapping_time(mapping_time: Optional[str]) -> bool:
    text = str(mapping_time or "").strip()
    if not text or text.lower() == "latest":
        return False
    try:
        float(text)
    except ValueError:
        return False
    return True


def recorded_1d2d_source_time(target_case: str) -> Optional[str]:
    """Handoff / snapshot time actually used to initialize the target."""
    if not target_case:
        return None
    case2 = _read_json_dict(os.path.join(target_case, "case_2d.json"))
    timing = case2.get("remap_timing") if isinstance(case2.get("remap_timing"), dict) else {}
    label = str(timing.get("source_time_label") or "").strip()
    if label and label.lower() != "latest":
        return label
    phys = timing.get("source_physical_time")
    if is_finite_number(phys):
        return f"{float(phys):.12g}"
    region = case2.get("remap_region") if isinstance(case2.get("remap_region"), dict) else {}
    phys = region.get("source_physical_time")
    if is_finite_number(phys):
        return f"{float(phys):.12g}"
    try:
        from remap_handoff_1d import read_handoff_metadata

        handoff = read_handoff_metadata(target_case) or {}
    except Exception:
        handoff = {}
    phys = handoff.get("source_physical_time")
    if phys is None:
        handoff_geom = handoff.get("actual_remap_geometry")
        if isinstance(handoff_geom, dict):
            phys = handoff_geom.get("source_physical_time")
    if phys is None:
        phys = handoff.get("handoff_time_s")
    if is_finite_number(phys):
        return f"{float(phys):.12g}"
    return None


def resolve_1d_to_2d(
    *,
    target_case: str,
    mapping_source: Optional[str],
    mapping_time: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str], Optional[str], str]:
    """Return (source_case, source_time, target_time, message) from metadata only."""
    if not target_case or not os.path.isdir(target_case):
        return None, None, None, "Current run does not contain the required validation data."
    source = str(mapping_source or "").strip()
    meta_path = os.path.join(target_case, "case_2d.json")
    if os.path.isfile(meta_path):
        payload = _read_json_dict(meta_path)
        mapping = payload.get("mapping") if isinstance(payload, dict) else None
        if isinstance(mapping, dict):
            meta_source = str(mapping.get("case_path") or "").strip()
            if meta_source and os.path.isdir(meta_source):
                source = meta_source
            elif not source:
                source = meta_source
            if not mapping_time:
                mapping_time = str(mapping.get("specific_time") or mapping.get("time_mode") or "")
    remap_meta = os.path.join(target_case, REMAP_2D_FILENAME)
    if os.path.isfile(remap_meta) and not mapping_time:
        parsed = parse_remap2d_ggui(remap_meta)
        mapping_time = parsed.get("time") or mapping_time
    if not source or not os.path.isdir(source):
        return None, None, None, "Remap source is not recorded in case metadata."
    target_time = first_initialized_time(target_case)
    if _is_specific_mapping_time(mapping_time):
        source_time = str(mapping_time).strip()
    else:
        source_time = recorded_1d2d_source_time(target_case)
        if not source_time:
            if str(mapping_time or "").strip().lower() == "latest":
                from openfoam_times_2d import list_numeric_time_entries

                times = list_numeric_time_entries(source)
                source_time = times[-1][1] if times else first_initialized_time(source)
            else:
                source_time = first_initialized_time(source)
    if not target_time:
        return source, source_time, None, "Target initialized time is not available."
    return source, source_time, target_time, ""


def resolve_2d_to_3d(
    *,
    target_case: str,
    remap_source_type: Optional[str],
    prepare_3d_transfer: Optional[str],
) -> Tuple[Optional[str], Optional[str], Optional[str], str]:
    if str(remap_source_type or "").strip().upper() == "1D":
        return None, None, None, (
            "Current 3D remap source is 1D radial (remap_radial.py), not a 2D→3D remap."
        )
    path = str(prepare_3d_transfer or "").strip()
    if not path:
        candidate = os.path.join(target_case or "", "prepare_3d_transfer.json")
        if os.path.isfile(candidate):
            path = candidate
        else:
            # Look on a sibling 2D case only if explicitly provided. Do not scan disk.
            return None, None, None, "2D→3D transfer metadata (prepare_3d_transfer.json) is not available."
    try:
        with open(path, encoding="utf-8") as handle:
            payload = json.loads(handle.read())
    except (OSError, json.JSONDecodeError, TypeError):
        return None, None, None, "2D→3D transfer metadata could not be read."
    source = str(payload.get("source_case") or "").strip()
    source_time = str(payload.get("source_time") or "").strip()
    if not source or not os.path.isdir(source):
        return None, None, None, "2D remap source path in transfer metadata does not exist."
    target_time = first_initialized_time(target_case)
    return source, source_time, target_time, ""


def _interpolate(src_r: np.ndarray, src_v: np.ndarray, query_r: np.ndarray) -> np.ndarray:
    order = np.argsort(src_r)
    r = src_r[order]
    v = src_v[order]
    if r.size < 2:
        return np.full(query_r.shape, np.nan)
    return np.interp(query_r, r, v, left=np.nan, right=np.nan)


def _shock_position(r: np.ndarray, values: np.ndarray) -> Optional[float]:
    if r.size < 3:
        return None
    keep = np.ones(r.size, dtype=bool)
    keep[1:] = np.diff(r) > 1.0e-15
    ru = r[keep]
    vu = values[keep]
    if ru.size < 3:
        return None
    g = np.gradient(vu, ru, edge_order=1)
    if not np.isfinite(g).any():
        return None
    return float(ru[int(np.nanargmax(np.abs(g)))])


ENERGY_GAMMA = 1.4
ENERGY_REFERENCE = (
    "Energy is the volumetric internal energy p/(gamma-1) with gamma 1.4, "
    "using the same reference on the source and the destination."
)


def ideal_energy_density(pressure: Sequence[float]) -> np.ndarray:
    return np.asarray(pressure, dtype=float) / (ENERGY_GAMMA - 1.0)


FIELD_UNITS = {
    "p": "Pa",
    "rho": "kg/m³",
    "U": "m/s",
    "T": "K",
    "alpha.c4": "",
}
FIELD_CANDIDATES = {
    "rho": ("rho", "rho.air"),
    "p": ("p",),
    "T": ("T",),
    "U": ("U",),
    "alpha.c4": ("alpha.c4",),
}


def field_unit(field: str) -> str:
    return FIELD_UNITS.get(str(field), "")


def compare_profiles(
    *,
    field: str,
    source_r: Sequence[float],
    source_v: Sequence[float],
    target_r: Sequence[float],
    target_v: Sequence[float],
    r_max: float,
    source_time: Optional[float],
    target_time: Optional[float],
    physical_time_offset: Optional[float] = None,
    correspondence: str = "",
) -> ProfileCompare:
    r_src = np.asarray(source_r, dtype=float)
    v_src = np.asarray(source_v, dtype=float)
    r_tgt = np.asarray(target_r, dtype=float)
    v_tgt = np.asarray(target_v, dtype=float)
    mask = np.isfinite(r_tgt) & np.isfinite(v_tgt) & (r_tgt <= float(r_max) + 1e-12)
    r = r_tgt[mask]
    tgt = v_tgt[mask]
    if r.size:
        order = np.argsort(r, kind="mergesort")
        r = r[order]
        tgt = tgt[order]
    src = _interpolate(r_src, v_src, r)
    abs_diff = np.abs(tgt - src)
    rel: list[Optional[float]] = []
    for a, b in zip(tgt, src):
        if is_finite_number(a) and is_finite_number(b) and abs(float(b)) > 1e-12:
            rel.append(float((a - b) / b))
        else:
            rel.append(None)
    dt = None
    src_phys = float(source_time) if is_finite_number(source_time) else None
    tgt_of = float(target_time) if is_finite_number(target_time) else None
    offset = float(physical_time_offset) if is_finite_number(physical_time_offset) else None
    tgt_phys = None
    if tgt_of is not None:
        tgt_phys = tgt_of + offset if offset is not None else tgt_of
    if src_phys is not None and tgt_phys is not None:
        dt = float(tgt_phys) - float(src_phys)
    sync = physical_times_synchronized(src_phys, tgt_of, offset=offset)
    src_list = [float(v) if is_finite_number(v) else float("nan") for v in src]
    tgt_list = [float(v) if is_finite_number(v) else float("nan") for v in tgt]
    interval = (float(r.min()) if r.size else 0.0, float(r.max()) if r.size else 0.0)
    finite_src = np.isfinite(src)
    finite_tgt = np.isfinite(tgt)
    peak_s = float(np.nanmax(src)) if finite_src.any() else None
    peak_t = float(np.nanmax(tgt)) if finite_tgt.any() else None
    peak_rs = float(r[int(np.nanargmax(src))]) if finite_src.any() else None
    peak_rt = float(r[int(np.nanargmax(tgt))]) if finite_tgt.any() else None
    msg = ""
    if not sync:
        msg = "Source and target physical times do not match; comparison is not synchronized."
    if r.size == 0:
        msg = "No overlapping samples inside the remap radius."
    note = correspondence or (
        "Source interpolated onto target samples at the same physical R, "
        "sorted by increasing R."
    )
    return ProfileCompare(
        field=field,
        r=tuple(float(x) for x in r),
        source=tuple(src_list),
        target=tuple(tgt_list),
        abs_diff=tuple(float(x) if is_finite_number(x) else float("nan") for x in abs_diff),
        rel_diff=tuple(rel),
        source_time=float(source_time) if is_finite_number(source_time) else None,
        target_time=float(target_time) if is_finite_number(target_time) else None,
        delta_t=dt,
        synchronized=sync,
        interval=interval,
        rms=rms_error(tgt_list, src_list),
        mae=mean_absolute_error(tgt_list, src_list),
        max_abs=max_absolute_error(tgt_list, src_list),
        max_rel=max_meaningful_relative_error(tgt_list, src_list),
        shock_source=_shock_position(r, src),
        shock_target=_shock_position(r, tgt),
        peak_source=peak_s,
        peak_target=peak_t,
        peak_r_source=peak_rs,
        peak_r_target=peak_rt,
        source_physical_time=src_phys,
        target_physical_time=tgt_phys,
        physical_time_offset=offset,
        message=msg,
        correspondence=note,
        n_pairs=int(r.size),
        remap_radius_m=float(r_max) if is_finite_number(r_max) else None,
        sorted_in_r=bool(r.size < 2 or np.all(np.diff(r) >= -1.0e-15)),
        field_unit=field_unit(field),
    )


def spherical_mass(r: Sequence[float], rho: Sequence[float]) -> Optional[float]:
    r_a = np.asarray(r, dtype=float)
    rho_a = np.asarray(rho, dtype=float)
    if r_a.size < 2:
        return None
    order = np.argsort(r_a)
    r_a = r_a[order]
    rho_a = rho_a[order]
    dr = np.diff(r_a)
    r_mid = 0.5 * (r_a[1:] + r_a[:-1])
    rho_mid = 0.5 * (rho_a[1:] + rho_a[:-1])
    return float(np.sum(rho_mid * 4.0 * math.pi * r_mid**2 * dr))


def wedge_mass(
    r: Sequence[float],
    z: Sequence[float],
    rho: Sequence[float],
    *,
    half_angle_deg: float = WEDGE_HALF_ANGLE_DEG,
    cell_volume: Optional[Sequence[float]] = None,
) -> Optional[float]:
    rho_a = np.asarray(rho, dtype=float)
    if cell_volume is not None:
        vol = np.asarray(cell_volume, dtype=float)
        n = min(rho_a.size, vol.size)
        if n == 0:
            return None
        return float(np.sum(rho_a[:n] * vol[:n]))
    r_a = np.asarray(r, dtype=float)
    z_a = np.asarray(z, dtype=float)
    n = min(r_a.size, z_a.size, rho_a.size)
    if n < 2:
        return None
    theta = 2.0 * math.radians(float(half_angle_deg))
    # Approximate dV = theta * r * dr * dz using unique spacings.
    dr = max(float(np.median(np.diff(np.unique(np.round(r_a[:n], 9))))), 1e-12)
    dz = max(float(np.median(np.diff(np.unique(np.round(z_a[:n], 9))))), 1e-12)
    return float(np.sum(rho_a[:n] * theta * np.maximum(r_a[:n], 0.0) * dr * dz))


def conservation_1d_2d(
    *,
    r_1d: Sequence[float],
    rho_1d: Sequence[float],
    alpha_1d: Optional[Sequence[float]],
    r_2d: Sequence[float],
    z_2d: Sequence[float],
    rho_2d: Sequence[float],
    alpha_2d: Optional[Sequence[float]],
    cell_volume_2d: Optional[Sequence[float]] = None,
    r_max: float,
) -> Tuple[ConservationCompare, ...]:
    mask1 = np.asarray(r_1d, dtype=float) <= float(r_max) + 1e-12
    r1 = np.asarray(r_1d, dtype=float)[mask1]
    rho1 = np.asarray(rho_1d, dtype=float)[mask1]
    m1 = spherical_mass(r1, rho1)
    m2_wedge = wedge_mass(r_2d, z_2d, rho_2d, cell_volume=cell_volume_2d)
    # Scale wedge to full sphere: full / wedge = 4π / theta.
    theta = 2.0 * math.radians(WEDGE_HALF_ANGLE_DEG)
    scale = 4.0 * math.pi / theta if theta > 0.0 else None
    m2 = m2_wedge * scale if m2_wedge is not None and scale is not None else None
    geom = "1D: dV=4*pi*r^2*dr ; 2D wedge scaled to 4*pi by 4*pi/theta_wedge"
    items = [
        ConservationCompare(
            quantity="total_mass",
            source=m1,
            target=m2,
            difference=(m2 - m1) if m1 is not None and m2 is not None else None,
            relative=((m2 - m1) / m1) if m1 not in (None, 0.0) and m2 is not None else None,
            geometry=geom,
        )
    ]
    if alpha_1d is not None and alpha_2d is not None:
        a1 = np.asarray(alpha_1d, dtype=float)[mask1] if len(alpha_1d) == len(r_1d) else np.asarray(alpha_1d, dtype=float)
        expl1 = spherical_mass(r1, rho1 * a1[: r1.size])
        expl2_w = wedge_mass(r_2d, z_2d, np.asarray(rho_2d) * np.asarray(alpha_2d), cell_volume=cell_volume_2d)
        expl2 = expl2_w * scale if expl2_w is not None and scale is not None else None
        items.append(
            ConservationCompare(
                quantity="explosive_mass",
                source=expl1,
                target=expl2,
                difference=(expl2 - expl1) if expl1 is not None and expl2 is not None else None,
                relative=((expl2 - expl1) / expl1) if expl1 not in (None, 0.0) and expl2 is not None else None,
                geometry=geom,
            )
        )
    return tuple(items)


@dataclass(frozen=True)
class ConservedQuantity:
    """One conserved comparison on the volume both sides actually integrate."""

    quantity: str
    status: str
    source: Optional[float]
    destination: Optional[float]
    difference: Optional[float]
    relative: Optional[float]
    source_volume: Optional[float]
    destination_volume: Optional[float]
    geometry: str
    message: str = ""


@dataclass(frozen=True)
class CumulativeCompare:
    radius: Tuple[float, ...]
    source: Tuple[float, ...]
    destination: Tuple[float, ...]
    outer_difference: Optional[float]
    table_difference: Optional[float]
    agrees: bool
    tolerance: float
    tolerance_reason: str


def _finite_series(values: Sequence[float]) -> Optional[np.ndarray]:
    try:
        array = np.asarray(values, dtype=float)
    except (TypeError, ValueError):
        return None
    if array.ndim != 1 or array.size < 2 or not np.all(np.isfinite(array)):
        return None
    return array


def spherical_cumulative(
    radius: Sequence[float], density: Sequence[float]
) -> Tuple[np.ndarray, np.ndarray]:
    """Shell sum of ``density`` dV, with dV = 4π r² dr. The last value matches ``spherical_mass``."""
    radius_a = _finite_series(radius)
    density_a = _finite_series(density)
    if radius_a is None or density_a is None or radius_a.size != density_a.size:
        return np.array([]), np.array([])
    order = np.argsort(radius_a)
    radius_a = radius_a[order]
    density_a = density_a[order]
    if np.any(np.diff(radius_a) < 0.0):
        return np.array([]), np.array([])
    total = 0.0
    out_r = []
    out_c = []
    for index in range(radius_a.size - 1):
        dr = float(radius_a[index + 1] - radius_a[index])
        if dr <= 0.0:
            continue
        r_mid = 0.5 * (float(radius_a[index + 1]) + float(radius_a[index]))
        d_mid = 0.5 * (float(density_a[index + 1]) + float(density_a[index]))
        total += d_mid * 4.0 * math.pi * r_mid ** 2 * dr
        out_r.append(float(radius_a[index + 1]))
        out_c.append(total)
    return np.asarray(out_r, dtype=float), np.asarray(out_c, dtype=float)


def _resample(source_r: np.ndarray, dest_r: np.ndarray, dest_d: np.ndarray) -> np.ndarray:
    order = np.argsort(dest_r)
    return np.interp(source_r, dest_r[order], dest_d[order])


def compare_cumulative(
    source_radius: Sequence[float],
    source_density: Sequence[float],
    destination_radius: Sequence[float],
    destination_density: Sequence[float],
    *,
    tolerance: float = 1.0e-9,
) -> CumulativeCompare:
    """Cumulative integrals on one radius set.

    The destination density is sampled onto the source radii first, and the
    table difference uses that same sampled field. The outer cumulative
    difference is then the same shell sum, so it matches the table to roundoff.
    ``tolerance`` is relative to the larger absolute total, or absolute when
    both totals are zero.
    """
    reason = (
        "Both curves and the table use one shell sum, dV = 4π r² dr, "
        "after the destination is sampled onto the source radii. "
        "The outer difference therefore matches the table to roundoff."
    )
    empty = CumulativeCompare((), (), (), None, None, False, tolerance, reason)
    source_r = _finite_series(source_radius)
    source_d = _finite_series(source_density)
    dest_r = _finite_series(destination_radius)
    dest_d = _finite_series(destination_density)
    if (
        source_r is None
        or source_d is None
        or dest_r is None
        or dest_d is None
        or source_r.size != source_d.size
        or dest_r.size != dest_d.size
    ):
        return empty
    lo = max(float(np.min(source_r)), float(np.min(dest_r)))
    hi = min(float(np.max(source_r)), float(np.max(dest_r)))
    if not (hi > lo):
        return empty
    keep = (source_r >= lo) & (source_r <= hi)
    if int(np.count_nonzero(keep)) < 2:
        return empty
    common_r = source_r[keep]
    common_s = source_d[keep]
    common_d = _resample(common_r, dest_r, dest_d)
    r_s, c_s = spherical_cumulative(common_r, common_s)
    r_d, c_d = spherical_cumulative(common_r, common_d)
    if r_s.size == 0 or r_s.size != r_d.size:
        return empty
    outer = float(c_d[-1] - c_s[-1])
    table = outer
    scale = max(abs(float(c_s[-1])), abs(float(c_d[-1])), 1.0)
    agrees = abs(outer - table) <= tolerance * scale
    return CumulativeCompare(
        tuple(float(v) for v in r_s),
        tuple(float(v) for v in c_s),
        tuple(float(v) for v in c_d),
        outer,
        table,
        agrees,
        tolerance,
        reason,
    )


def conserved_on_common_volume(
    quantity: str,
    source_radius: Sequence[float],
    source_density: Sequence[float],
    destination_radius: Sequence[float],
    destination_density: Sequence[float],
    *,
    geometry: str,
) -> ConservedQuantity:
    """Compare one volumetric density. Missing or incompatible samples are insufficient evidence."""
    cumulative = compare_cumulative(
        source_radius, source_density, destination_radius, destination_density
    )
    volume = compare_cumulative(
        source_radius,
        np.ones(len(source_radius), dtype=float),
        destination_radius,
        np.ones(len(destination_radius), dtype=float),
    )
    if cumulative.outer_difference is None or not cumulative.source:
        return ConservedQuantity(
            quantity=quantity,
            status="insufficient evidence",
            source=None,
            destination=None,
            difference=None,
            relative=None,
            source_volume=None,
            destination_volume=None,
            geometry=geometry,
            message="The source and destination do not share a radius interval with at least two samples.",
        )
    source = float(cumulative.source[-1])
    destination = float(cumulative.destination[-1])
    difference = destination - source
    relative = None if source == 0.0 else difference / source
    return ConservedQuantity(
        quantity=quantity,
        status="compared",
        source=source,
        destination=destination,
        difference=difference,
        relative=relative,
        source_volume=None if not volume.source else float(volume.source[-1]),
        destination_volume=None if not volume.destination else float(volume.destination[-1]),
        geometry=geometry,
        message=cumulative.tolerance_reason,
    )


def cells_on_ray(
    points: Sequence[Sequence[float]],
    centre: Sequence[float],
    direction: Sequence[float],
    half_width: float,
) -> np.ndarray:
    """Distances from ``centre`` along ``direction`` for cells inside the ray tube."""
    pts = np.asarray(points, dtype=float)
    origin = np.asarray(centre, dtype=float)
    vector = np.asarray(direction, dtype=float)
    if pts.ndim != 2 or pts.shape[1] != 3 or origin.size != 3 or vector.size != 3:
        return np.array([])
    length = float(np.linalg.norm(vector))
    if length == 0.0 or not np.isfinite(half_width) or half_width < 0.0:
        return np.array([])
    unit = vector / length
    relative = pts - origin
    along = relative @ unit
    perpendicular = relative - along[:, None] * unit
    offset = np.linalg.norm(perpendicular, axis=1)
    keep = (along >= 0.0) & (offset <= float(half_width))
    return along[keep]


def resolve_stored_field_name(case_dir: str, time_label: str, field: str) -> str:
    for name in FIELD_CANDIDATES.get(str(field), (str(field),)):
        path = os.path.join(case_dir, time_label, name)
        if os.path.isfile(path):
            return name
    return str(field)


def load_physical_radial_profile(
    case_dir: str,
    time_label: str,
    field: str,
    *,
    dim: str = "1d",
    charge_centre: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    ray_half_width: Optional[float] = None,
    direction: str = "+X",
) -> Tuple[np.ndarray, np.ndarray, str]:
    """Load a 1D function of physical R from the charge centre, sorted in R.

    1D uses spherical cell-centre radius. 2D uses Euclidean R from the charge
    centre. When ``ray_half_width`` is set, only the charge-height row is kept
    so the series is a single physical ray rather than every mesh cell.
    """
    stored = resolve_stored_field_name(case_dir, time_label, field)
    values = read_vol_field(case_dir, time_label, stored)
    centres = read_cell_centres(case_dir, time_label)
    if values is None:
        return np.array([]), np.array([]), f"Field {stored} is not available at time {time_label}."
    if centres is None:
        return np.array([]), np.array([]), "Cell centres are not available; physical R cannot be formed."
    n = min(centres.shape[0], values.shape[0] if values.ndim > 1 else values.size)
    pts = np.asarray(centres[:n], dtype=float)
    kind = str(dim or "").strip().lower()
    if values.ndim > 1:
        if stored.upper() == "U":
            if kind in ("2d", "3d", "axisymmetric_2d"):
                r_vec = pts[:, : values.shape[1]] - np.asarray(charge_centre[: values.shape[1]], dtype=float)
                rad = np.linalg.norm(r_vec, axis=1)
                rad = np.maximum(rad, 1.0e-20)
                values = np.sum(values[:n, : r_vec.shape[1]] * r_vec, axis=1) / rad
            else:
                # Same radial speed the remap transfers (1D |U|), not the wedge Ux.
                values = np.linalg.norm(values[:n], axis=1)
        else:
            values = np.linalg.norm(values[:n], axis=1)
    else:
        values = np.asarray(values[:n], dtype=float)
    if kind in ("1d", "spherical_1d", ""):
        r = spherical_radii(pts)
        note = ""
    else:
        r = physical_radius_from_centre(pts, charge_centre)
        if is_finite_number(ray_half_width) and float(ray_half_width) > 0.0 and pts.ndim == 2 and pts.shape[1] > 1:
            axis = {"+X": 1, "+Y": 0, "+Z": 2}.get(str(direction or "+X").strip(), 1)
            if axis >= pts.shape[1]:
                return np.array([]), np.array([]), "This direction is not present in the destination mesh."
            offset = np.abs(pts[:, axis] - float(charge_centre[axis] if axis < len(charge_centre) else 0.0))
            best = int(np.argmin(offset))
            if offset[best] > float(ray_half_width) + 1e-12:
                return np.array([]), np.array([]), (
                    "No target cells lie on the selected ray inside the remap radius."
                )
            keep = np.abs(pts[:, axis] - float(pts[best, axis])) <= 1.0e-9
            r = r[keep]
            values = values[keep]
        note = ""
    order = np.argsort(r, kind="mergesort")
    return r[order], values[order], note


def load_line_from_case(
    case_dir: str, time_label: str, field: str, *, dim: str = "1d"
) -> Tuple[np.ndarray, np.ndarray]:
    geometry = "spherical_1d" if str(dim).strip().lower() == "1d" else "axisymmetric_2d"
    stored = resolve_stored_field_name(case_dir, time_label, field)
    if stored == "U":
        return read_1d_profile(case_dir, time_label, "U", geometry=geometry)
    return read_1d_profile(case_dir, time_label, stored, geometry=geometry)
