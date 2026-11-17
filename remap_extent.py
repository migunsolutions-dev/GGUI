"""Transfer extent is the source model's configured domain, never a user override.

1D → 2D / 1D → 3D: source 1D Domain Radius.
2D → 3D: not implemented as a solver path; the radial extent reader still exists
so an unsupported attempt can name the source domain instead of inventing one.

Mesh padding (standalone outlet pad, field_r_max) is not the domain.
A smaller terminate-at-radius value stops the run; it does not shrink transfer.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

RADIUS_POLICY = "source_configured_domain"
CLARIFY_SOURCE_DOMAIN = (
    "The source configured domain radius is missing or not reliable. "
    "Regenerate the source run, or pick a case that records Domain Radius "
    "in its completion/snapshot metadata. Transfer will not invent a default."
)


def _positive(raw: Any) -> Optional[float]:
    if isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value <= 0.0:
        return None
    return value


def _read_json(path: str) -> Dict[str, Any]:
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


@dataclass(frozen=True)
class TransferExtent:
    ok: bool
    radius_m: Optional[float]
    height_m: Optional[float] = None
    source_dimension: str = "1d"
    message: str = ""
    needs_clarification: bool = False
    mesh_r_max_m: Optional[float] = None
    stop_radius_m: Optional[float] = None

    @property
    def blocked(self) -> bool:
        return not self.ok


def configured_domain_radius_1d(case_dir: str) -> TransferExtent:
    """Configured 1D Domain Radius from source metadata only."""
    if not case_dir or not os.path.isdir(case_dir):
        return TransferExtent(
            ok=False,
            radius_m=None,
            message="The selected 1D source case does not exist.",
            needs_clarification=True,
        )
    snap = _read_json(os.path.join(case_dir, "ggui_remap_snapshot_1d.json"))
    completion = _read_json(os.path.join(case_dir, "ggui_1d_run_completion.json"))
    handoff = _read_json(os.path.join(case_dir, "ggui_remap_handoff.json"))
    case_json = _read_json(os.path.join(case_dir, "case_1d.json"))

    mesh_r_max = _positive(
        snap.get("field_r_max_m") or handoff.get("field_r_max_m")
    )
    stop_r = _positive(
        completion.get("requested_stop_radius_m")
        or snap.get("requested_stop_radius_m")
        or handoff.get("requested_stop_radius_m")
    )

    for raw in (
        snap.get("configured_domain_radius_m"),
        completion.get("configured_domain_radius_m"),
        handoff.get("configured_domain_radius_m"),
        handoff.get("source_domain_radius_m"),
        case_json.get("radius"),
        (case_json.get("domain") or {}).get("radius_m")
        if isinstance(case_json.get("domain"), dict)
        else None,
    ):
        found = _positive(raw)
        if found is not None:
            return TransferExtent(
                ok=True,
                radius_m=found,
                source_dimension="1d",
                message=f"Transfer extent is the source 1D domain radius {found:g} m.",
                mesh_r_max_m=mesh_r_max,
                stop_radius_m=stop_r,
            )

    # Legacy 1D remap metadata stored inputs.radius as remap_radius_m.
    legacy = _positive(
        completion.get("remap_radius_m")
        or snap.get("remap_radius_m")
        or handoff.get("remap_radius_m")
    )
    if legacy is not None:
        return TransferExtent(
            ok=True,
            radius_m=legacy,
            source_dimension="1d",
            message=(
                f"Transfer extent recovered from legacy 1D remap metadata: "
                f"domain radius {legacy:g} m."
            ),
            mesh_r_max_m=mesh_r_max,
            stop_radius_m=stop_r,
        )

    return TransferExtent(
        ok=False,
        radius_m=None,
        source_dimension="1d",
        message=CLARIFY_SOURCE_DOMAIN,
        needs_clarification=True,
        mesh_r_max_m=mesh_r_max,
        stop_radius_m=stop_r,
    )


def configured_domain_extent_2d(case_dir: str) -> TransferExtent:
    """Configured 2D radial (and axial) domain from case_2d.json."""
    if not case_dir or not os.path.isdir(case_dir):
        return TransferExtent(
            ok=False,
            radius_m=None,
            source_dimension="2d",
            message="The selected 2D source case does not exist.",
            needs_clarification=True,
        )
    data = _read_json(os.path.join(case_dir, "case_2d.json"))
    domain = data.get("domain") if isinstance(data.get("domain"), dict) else {}
    radius = _positive(
        domain.get("effective_radius")
        or domain.get("radius_m")
        or domain.get("requested_radius")
        or data.get("radius")
    )
    height = _positive(
        domain.get("effective_height")
        or domain.get("height_m")
        or domain.get("requested_height")
        or data.get("height")
    )
    if radius is None:
        return TransferExtent(
            ok=False,
            radius_m=None,
            height_m=height,
            source_dimension="2d",
            message=(
                "The 2D source configured radial domain is missing. "
                "Regenerate the 2D case so case_2d.json records the domain."
            ),
            needs_clarification=True,
        )
    return TransferExtent(
        ok=True,
        radius_m=radius,
        height_m=height,
        source_dimension="2d",
        message=(
            f"Transfer extent is the source 2D radial domain {radius:g} m"
            + (f", height {height:g} m" if height is not None else "")
            + "."
        ),
    )


def destination_2d_coverage_error(
    *,
    domain_radius_m: float,
    domain_height_m: float,
    hob_m: float,
    source_radius_m: float,
    ground_z: float = 0.0,
) -> Optional[str]:
    """If the 2D mesh cannot hold the source sphere, say what must change."""
    r_src = _positive(source_radius_m)
    r_dom = _positive(domain_radius_m)
    h_dom = _positive(domain_height_m)
    if r_src is None:
        return CLARIFY_SOURCE_DOMAIN
    if r_dom is None or h_dom is None:
        return "The 2D destination domain is not a positive radius and height."
    try:
        hob = float(hob_m)
    except (TypeError, ValueError):
        hob = 0.0
    if not math.isfinite(hob):
        hob = 0.0
    z_hi = hob + r_src
    z_lo = max(float(ground_z), hob - r_src)
    parts: List[str] = []
    if r_dom + 1e-12 < r_src:
        parts.append(
            f"2D Radius {r_dom:g} m is smaller than the source 1D domain "
            f"{r_src:g} m. Increase 2D Radius to at least {r_src:g} m."
        )
    if h_dom + 1e-12 < z_hi:
        parts.append(
            f"2D Height {h_dom:g} m does not cover HOB {hob:g} m + source "
            f"domain {r_src:g} m ({z_hi:g} m). Increase 2D Height to at least "
            f"{z_hi:g} m."
        )
    if z_lo < float(ground_z) - 1e-12:
        parts.append(
            "The source sphere extends below the 2D ground plane; that portion "
            "is omitted by the mesh, not by a silent radius clip."
        )
    if not parts:
        return None
    parts.append("The source solution will not be clipped to fit this destination.")
    return " ".join(parts)


def destination_3d_coverage_error(
    *,
    min_point: Sequence[float],
    max_point: Sequence[float],
    origin: Sequence[float],
    source_radius_m: float,
) -> Optional[str]:
    r_src = _positive(source_radius_m)
    if r_src is None:
        return CLARIFY_SOURCE_DOMAIN
    try:
        lo = [float(v) for v in min_point[:3]]
        hi = [float(v) for v in max_point[:3]]
        org = [float(v) for v in origin[:3]]
    except (TypeError, ValueError, IndexError):
        return "The 3D destination box or remap origin is not valid."
    names = ("X", "Y", "Z")
    parts: List[str] = []
    for i, axis in enumerate(names):
        left = org[i] - lo[i]
        right = hi[i] - org[i]
        if left + 1e-12 < r_src or right + 1e-12 < r_src:
            need_lo = org[i] - r_src
            need_hi = org[i] + r_src
            parts.append(
                f"3D {axis} span [{lo[i]:g}, {hi[i]:g}] m does not contain a "
                f"sphere of radius {r_src:g} m about {org[i]:g} m "
                f"(need [{need_lo:g}, {need_hi:g}] m)."
            )
    if not parts:
        return None
    parts.append("The source solution will not be clipped to fit this destination.")
    return " ".join(parts)


def transfer_limit_notes(case_dir: str, mapped_radius: float = 0.0) -> List[str]:
    """GUI / preflight notes. ``mapped_radius`` is ignored as an override."""
    del mapped_radius
    extent = configured_domain_radius_1d(case_dir)
    notes: List[str] = []
    if extent.message:
        notes.append(extent.message)
    if extent.stop_radius_m is not None and extent.radius_m is not None:
        if extent.stop_radius_m + 1e-12 < extent.radius_m:
            notes.append(
                f"Terminate-at-radius {extent.stop_radius_m:g} m stops the 1D run "
                f"only; transfer extent remains the source domain {extent.radius_m:g} m."
            )
    if extent.mesh_r_max_m is not None and extent.radius_m is not None:
        if extent.mesh_r_max_m > extent.radius_m + 1e-9:
            notes.append(
                f"Source mesh extends to {extent.mesh_r_max_m:.6g} m; that padding "
                "is numerical and is not part of the transfer extent."
            )
    return notes
