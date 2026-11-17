"""HOB / single-reflection feature extraction from a 2D pressure snapshot.

Triple-point tracking uses the instantaneous pressure field and |grad(p)|.
Peak-overpressure maps are never used as the TP source.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

from validation.metrics import is_finite_number

INSUFFICIENT_HOB_SAMPLES = "Not enough finite (r, z, p) samples for HOB extraction."
NO_TRIPLE_POINT_YET = "No identifiable triple point yet."
FRONT_UNRESOLVED = "Detected front does not separate into incident shock and Mach stem."
WEAK_FRONT = "Shock indicator is too weak for a confident front."
OPEN_GROUND_HOB = (
    "Ground is open/transmitting. HOB Mach-stem and triple-point comparison "
    "requires a reflecting ground (U type slip)."
)
DETECTION_VERSION = "leading-front-v3"

_REFLECTING_U = {"slip", "symmetry", "symmetryplane", "wall", "noslip", "fixedvalue"}
_OPEN_U = {
    "zerogradient",
    "pressurewavetransmissive",
    "wavetransmissive",
    "inletoutlet",
    "freestream",
}


@dataclass(frozen=True)
class ShockFronts:
    r: np.ndarray
    z: np.ndarray
    pressure: np.ndarray
    grad_mag: np.ndarray
    r_shock: np.ndarray
    z_shock: np.ndarray
    triple_point: Optional[Tuple[float, float]]
    mach_stem_height: Optional[float]
    z_ground: float
    confidence: float
    reason: str = ""
    structured: bool = False


@dataclass(frozen=True)
class TriplePointSample:
    time_s: float
    x_tp: Optional[float]
    z_tp: Optional[float]
    hm: Optional[float]
    reason: str = ""


def _regular_grid(
    r: np.ndarray,
    z: np.ndarray,
    p: np.ndarray,
    *,
    n_r: int = 80,
    n_z: int = 80,
) -> Optional[Tuple[np.ndarray, np.ndarray, np.ndarray]]:
    r = np.asarray(r, dtype=float).ravel()
    z = np.asarray(z, dtype=float).ravel()
    p = np.asarray(p, dtype=float).ravel()
    mask = np.isfinite(r) & np.isfinite(z) & np.isfinite(p)
    r, z, p = r[mask], z[mask], p[mask]
    if r.size < 8:
        return None
    r_edges = np.linspace(float(r.min()), float(r.max()), n_r + 1)
    z_edges = np.linspace(float(z.min()), float(z.max()), n_z + 1)
    sums, _, _ = np.histogram2d(r, z, bins=(r_edges, z_edges), weights=p)
    counts, _, _ = np.histogram2d(r, z, bins=(r_edges, z_edges))
    with np.errstate(invalid="ignore", divide="ignore"):
        grid = np.divide(sums, counts, out=np.full_like(sums, np.nan), where=counts > 0)
    r_cent = 0.5 * (r_edges[:-1] + r_edges[1:])
    z_cent = 0.5 * (z_edges[:-1] + z_edges[1:])
    return r_cent, z_cent, grid


def _empty_fronts(reason: str, z_ground: float = 0.0) -> ShockFronts:
    empty = np.zeros((0, 0), dtype=float)
    return ShockFronts(
        r=empty,
        z=empty,
        pressure=empty,
        grad_mag=empty,
        r_shock=np.array([], dtype=float),
        z_shock=np.array([], dtype=float),
        triple_point=None,
        mach_stem_height=None,
        z_ground=float(z_ground),
        confidence=0.0,
        reason=reason,
    )


def _as_structured(
    r: np.ndarray, z: np.ndarray, p: np.ndarray
) -> Optional[Tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Detect i-fastest blockMesh ordering. Do not histogram onto a coarser grid."""
    n = int(p.size)
    if n < 16:
        return None
    z0 = float(z[0])
    nr = 1
    while nr < n and abs(float(z[nr]) - z0) <= 1e-12:
        nr += 1
    if nr < 8 or n % nr != 0:
        return None
    nz = n // nr
    if nz < 8:
        return None
    return r.reshape(nz, nr), z.reshape(nz, nr), p.reshape(nz, nr)


def _leading_front_by_height(
    r: np.ndarray,
    z: np.ndarray,
    p: np.ndarray,
    *,
    p_atm: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Outermost overpressure at each height. Inner rarefaction is not the front."""
    atm = float(p_atm) if is_finite_number(p_atm) and float(p_atm) > 0.0 else 101325.0
    outer = r >= np.quantile(r, 0.92)
    p_outer = float(np.median(p[outer])) if np.any(outer) else atm
    if p_outer > 1.4 * atm:
        p_outer = atm
    span = max(float(np.nanmax(p) - p_outer), 0.0)
    thr = p_outer + max(8000.0, 0.08 * span)
    z_sorted = np.sort(np.unique(np.round(z, 12)))
    dz = float(np.median(np.diff(z_sorted))) if z_sorted.size > 1 else 0.0
    if dz > 0.0:
        z_u = np.unique(np.round(z / dz) * dz)
        z_tol = 0.51 * dz
    else:
        z_u = z_sorted
        z_tol = 1e-9
    r_front = []
    z_front = []
    for zj in z_u:
        sl = np.abs(z - zj) <= z_tol
        if not np.any(sl):
            continue
        order = np.argsort(r[sl])
        rr = r[sl][order]
        pp = p[sl][order]
        hit = np.where(pp >= thr)[0]
        if hit.size == 0:
            continue
        r_front.append(float(rr[hit[-1]]))
        z_front.append(float(zj))
    return np.asarray(r_front, dtype=float), np.asarray(z_front, dtype=float)


def _break_jumps(r_f: np.ndarray, z_f: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    if r_f.size < 2:
        return r_f, z_f
    step = np.abs(np.diff(r_f))
    med = float(np.median(step[np.isfinite(step)])) if np.any(np.isfinite(step)) else 0.0
    dz = float(np.median(np.abs(np.diff(z_f)))) if z_f.size else 0.0
    jump = max(3.0 * max(med, 1e-6), 2.0 * max(dz, 1e-6))
    r_out = [r_f[0]]
    z_out = [z_f[0]]
    for i in range(1, r_f.size):
        if abs(r_f[i] - r_f[i - 1]) > jump:
            r_out.append(np.nan)
            z_out.append(np.nan)
        r_out.append(r_f[i])
        z_out.append(z_f[i])
    return np.asarray(r_out, dtype=float), np.asarray(z_out, dtype=float)


def _triple_point_from_stem(
    r_f: np.ndarray,
    z_f: np.ndarray,
    *,
    z_ground: float,
    charge_z: Optional[float],
    min_confidence: float,
) -> Tuple[Optional[Tuple[float, float]], Optional[float], float, str]:
    finite = np.isfinite(r_f) & np.isfinite(z_f)
    z_s = z_f[finite]
    r_s = r_f[finite]
    order = np.argsort(z_s)
    z_s, r_s = z_s[order], r_s[order]
    if z_s.size < 8:
        return None, None, 0.0, INSUFFICIENT_HOB_SAMPLES
    z_g = float(z_ground)
    if float(z_s.max()) <= z_g:
        return None, None, 0.0, "No shock-front samples above the ground plane."
    dz = float(np.median(np.diff(z_s))) if z_s.size > 1 else 0.0
    dr_dz = np.gradient(r_s, z_s, edge_order=1)
    vertical = 0.35
    near_g = z_s <= z_g + max(4.0 * max(dz, 0.0), 0.08 * max(float(z_s.max() - z_g), max(dz, 1e-6)))
    if int(np.count_nonzero(near_g)) >= 3 and float(np.median(np.abs(dr_dz[near_g]))) > vertical:
        return None, None, 0.0, NO_TRIPLE_POINT_YET
    stem_from_ground = []
    for i, (zi, dri) in enumerate(zip(z_s, dr_dz)):
        if zi < z_g - 0.5 * max(dz, 0.0):
            continue
        if abs(float(dri)) <= vertical:
            stem_from_ground.append(i)
            continue
        break
    if len(stem_from_ground) < 4:
        return None, None, 0.0, NO_TRIPLE_POINT_YET
    last = stem_from_ground[-1]
    z_tp = float(z_s[last])
    r_tp = float(r_s[last])
    hm = float(z_tp - z_g)
    z_top = float(z_s.max())
    if z_tp <= z_g + max(3.0 * max(dz, 1e-6), 1e-4):
        return None, None, 0.0, NO_TRIPLE_POINT_YET
    if z_tp >= 0.95 * z_top:
        return None, None, 0.0, "Detected kink is at the domain boundary; triple point not claimed."
    above = z_s > z_tp + max(dz, 0.0)
    if int(np.count_nonzero(above)) < 4:
        return None, None, 0.0, FRONT_UNRESOLVED
    z_c = float(charge_z) if is_finite_number(charge_z) else float(z_s[int(np.argmax(r_s))])
    span = max(float(z_c - z_g), max(dz, 1e-6))
    confidence = float(min(1.0, hm / max(0.2 * span, max(dz, 1e-6))))
    if confidence < min_confidence:
        return None, None, 0.0, "Triple-point evidence is below threshold."
    return (r_tp, z_tp), hm, confidence, ""


def extract_fronts(
    r: Sequence[float],
    z: Sequence[float],
    pressure: Sequence[float],
    *,
    z_ground: Optional[float] = None,
    min_confidence: float = 0.25,
    charge_z: Optional[float] = None,
    p_atm: float = 101325.0,
) -> ShockFronts:
    r_a = np.asarray(r, dtype=float).ravel()
    z_a = np.asarray(z, dtype=float).ravel()
    p_a = np.asarray(pressure, dtype=float).ravel()
    mask = np.isfinite(r_a) & np.isfinite(z_a) & np.isfinite(p_a)
    r_a, z_a, p_a = r_a[mask], z_a[mask], p_a[mask]
    zg = float(z_ground) if is_finite_number(z_ground) else (float(np.nanmin(z_a)) if z_a.size else 0.0)
    if r_a.size < 8:
        return _empty_fronts(INSUFFICIENT_HOB_SAMPLES, zg)
    structured = _as_structured(r_a, z_a, p_a)
    if structured is not None:
        rr, zz, pp = structured
        display_r, display_z, display_p = rr, zz, pp
        dr = float(np.median(np.abs(np.diff(rr[0])))) if rr.shape[1] > 1 else 1.0
        dz = float(np.median(np.abs(np.diff(zz[:, 0])))) if rr.shape[0] > 1 else 1.0
        gr, gz = np.gradient(pp, dz, dr, edge_order=1)
        mag = np.hypot(gr, gz)
        is_struct = True
    else:
        display_r, display_z, display_p = r_a, z_a, p_a
        mag = np.zeros((0, 0), dtype=float)
        is_struct = False
    r_f, z_f = _leading_front_by_height(r_a, z_a, p_a, p_atm=p_atm)
    if r_f.size < 6:
        return ShockFronts(
            r=display_r,
            z=display_z,
            pressure=display_p,
            grad_mag=mag,
            r_shock=np.array([], dtype=float),
            z_shock=np.array([], dtype=float),
            triple_point=None,
            mach_stem_height=None,
            z_ground=zg,
            confidence=0.0,
            reason=WEAK_FRONT,
            structured=is_struct,
        )
    r_line, z_line = _break_jumps(r_f, z_f)
    tp, hm, confidence, reason = _triple_point_from_stem(
        r_f, z_f, z_ground=zg, charge_z=charge_z, min_confidence=min_confidence
    )
    return ShockFronts(
        r=display_r,
        z=display_z,
        pressure=display_p,
        grad_mag=mag,
        r_shock=r_line,
        z_shock=z_line,
        triple_point=tp,
        mach_stem_height=hm,
        z_ground=zg,
        confidence=confidence,
        reason=reason,
        structured=is_struct,
    )


def trajectory(
    samples: Sequence[TriplePointSample],
) -> Tuple[Tuple[float, ...], Tuple[float, ...], Tuple[float, ...]]:
    times: List[float] = []
    xs: List[float] = []
    hs: List[float] = []
    for sample in samples:
        if sample.x_tp is None or sample.hm is None:
            continue
        times.append(float(sample.time_s))
        xs.append(float(sample.x_tp))
        hs.append(float(sample.hm))
    return tuple(times), tuple(xs), tuple(hs)


def image_source_reflected_arrival(
    *,
    source_xyz: Tuple[float, float, float],
    observer_xyz: Tuple[float, float, float],
    z_ground: float,
    shock_speed: float,
) -> Optional[float]:
    """Geometric image-source path length / shock speed. Not a pressure model."""
    if not is_finite_number(shock_speed) or float(shock_speed) <= 0.0:
        return None
    sx, sy, sz = (float(v) for v in source_xyz)
    ox, oy, oz = (float(v) for v in observer_xyz)
    image_z = 2.0 * float(z_ground) - sz
    dist = math_dist((sx, sy, image_z), (ox, oy, oz))
    return dist / float(shock_speed)


def math_dist(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return float(np.linalg.norm(np.array(a, dtype=float) - np.array(b, dtype=float)))


def _read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def _patch_type(text: str, patch: str) -> Optional[str]:
    if not text or not patch:
        return None
    match = re.search(
        rf"\b{re.escape(patch)}\s*\{{[^}}]*?type\s+(\w+)\s*;",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    return match.group(1) if match else None


def ground_reflection_compatible(case_dir: str) -> Tuple[bool, str]:
    """True when HOB reflection/triple-point claims are compatible with the ground BC."""
    if not case_dir:
        return True, ""
    u_text = ""
    for folder in ("0", "0.orig"):
        for name in ("U", "U.orig"):
            u_text = _read_text(os.path.join(case_dir, folder, name))
            if u_text:
                break
        if u_text:
            break
    ground_type = None
    for patch in ("ground", "minZ", "bottom", "floor"):
        ground_type = _patch_type(u_text, patch)
        if ground_type:
            break
    json_bottom = ""
    for name in ("case_2d.json", "case_3d.json"):
        raw = _read_text(os.path.join(case_dir, name))
        if not raw:
            continue
        match = re.search(r'"bottom_boundary"\s*:\s*"([^"]+)"', raw)
        if match:
            json_bottom = match.group(1)
            break
    if json_bottom.lower().startswith("open"):
        return False, OPEN_GROUND_HOB
    if ground_type is None:
        return True, ""
    kind = ground_type.lower()
    if kind in _REFLECTING_U:
        return True, ""
    if kind in _OPEN_U:
        return False, OPEN_GROUND_HOB
    return True, ""
