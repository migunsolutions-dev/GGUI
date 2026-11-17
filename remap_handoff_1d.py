"""Pre-arrival terminate-at-radius: stop while the leading shock is still inside R_stop.

Transfer extent is the source configured domain (see remap_extent). A smaller
explicit stopping radius controls termination only.

The watchdog sits at R_detect = R_stop - margin, and fires on the outgoing
primary shock (p/p_atm), not on the location of maximum pressure.

Margin accounts for:
- locating the leading front to a cell (LOCATE_CELLS * dr)
- wave advance before the next watchdog sample (interval * CFL * dr)
- writeNow / adaptation slack (WRITE_CELLS * dr)
- Python probe-file poll missing samples (POLL_STEPS * CFL * dr)

Qt-free. No full-field scan during the run.
"""
from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, Iterable, Optional, Sequence

# Conservative cell counts that compose the pre-arrival margin.
PRE_ARRIVAL_LOCATE_CELLS = 2
PRE_ARRIVAL_WRITE_CELLS = 2
PRE_ARRIVAL_POLL_STEPS = 12
# Watchdog probe write interval. The pre-arrival margin uses the same count so
# a coarser sample cannot overtake R_stop. Not used for 2D/3D watchdogs.
PRE_ARRIVAL_DETECT_INTERVAL_STEPS = 10
# Alias kept for older tests/imports: total cells in the default CFL=0.5 margin.
REMAP_FRONT_BUFFER_CELLS_1D = 10
HANDOFF_FILENAME = "ggui_remap_handoff.json"
HANDOFF_RULE = (
    "R_detect = R_stop - (LOCATE_CELLS + WRITE_CELLS)*dr "
    "- (DETECT_INTERVAL + POLL_STEPS)*maxCo*dr"
)
# Strong-shock discriminator: p / p_atm. Acoustic/precursor plateaus stay
# near 1; the primary blast front is a compression of this order or larger.
PRIMARY_SHOCK_COMPRESSION_RATIO = 2.0
HANDOFF_CRITERION = (
    "primary_shock_pre_arrival: watchdog_probe at R_detect "
    "reaches p/p_atm >= PRIMARY_SHOCK_COMPRESSION_RATIO while the leading "
    "front is still inside R_stop; "
    + HANDOFF_RULE
)


class HandoffGeometryError(ValueError):
    """R_stop is too small for a conservative pre-arrival detection station."""


def pre_arrival_margin_m(
    dr_1d: float,
    *,
    max_cfl: float = 0.5,
    detection_interval_steps: int = PRE_ARRIVAL_DETECT_INTERVAL_STEPS,
    locate_cells: int = PRE_ARRIVAL_LOCATE_CELLS,
    write_cells: int = PRE_ARRIVAL_WRITE_CELLS,
    poll_steps: int = PRE_ARRIVAL_POLL_STEPS,
) -> float:
    """Distance that keeps the written leading front inside R_stop."""
    try:
        dr = float(dr_1d)
        cfl = float(max_cfl)
        n_det = int(detection_interval_steps)
        n_loc = int(locate_cells)
        n_write = int(write_cells)
        n_poll = int(poll_steps)
    except (TypeError, ValueError) as exc:
        raise HandoffGeometryError(
            "Pre-arrival margin needs a positive cell size and CFL."
        ) from exc
    if not math.isfinite(dr) or dr <= 0.0:
        raise HandoffGeometryError("1D cell size must be a positive finite length.")
    if not math.isfinite(cfl) or cfl <= 0.0:
        raise HandoffGeometryError("CFL / maxCo must be a positive finite number.")
    if min(n_det, n_loc, n_write, n_poll) < 0 or n_det < 1:
        raise HandoffGeometryError("Pre-arrival step counts must be non-negative.")
    per_step = cfl * dr
    return (n_loc + n_write) * dr + (n_det + n_poll) * per_step


def physical_buffer_m(
    dr_1d: float,
    buffer_cells: int = REMAP_FRONT_BUFFER_CELLS_1D,
    *,
    max_cfl: float = 0.5,
) -> float:
    """Backward-compatible name: pre-arrival margin (cells arg ignored)."""
    del buffer_cells
    return pre_arrival_margin_m(dr_1d, max_cfl=max_cfl)


def handoff_radius_m(
    r_stop: float,
    dr_1d: float,
    buffer_cells: int = REMAP_FRONT_BUFFER_CELLS_1D,
    *,
    max_cfl: float = 0.5,
    detection_interval_steps: int = PRE_ARRIVAL_DETECT_INTERVAL_STEPS,
) -> float:
    """Watchdog / detection radius strictly inside R_stop.

    Does not change the source-domain transfer extent.
    """
    del buffer_cells
    try:
        r = float(r_stop)
        dr = float(dr_1d)
    except (TypeError, ValueError) as exc:
        raise HandoffGeometryError(
            "Terminate-at-radius needs a positive stop radius and 1D cell size."
        ) from exc
    if not math.isfinite(r) or r <= 0.0:
        raise HandoffGeometryError("Stop radius must be a positive finite length.")
    if not math.isfinite(dr) or dr <= 0.0:
        raise HandoffGeometryError("1D cell size must be a positive finite length.")
    margin = pre_arrival_margin_m(
        dr, max_cfl=max_cfl, detection_interval_steps=detection_interval_steps
    )
    if r <= margin:
        raise HandoffGeometryError(
            f"Stop radius {r:g} m is too small for a conservative pre-arrival "
            f"margin of {margin:g} m at dr={dr:g} m, maxCo={float(max_cfl):g}. "
            "Increase Domain Radius / stop radius, or coarsen the 1D cell size."
        )
    return r - margin


def primary_shock_compression_ratio(pressure: float, p_atm: float) -> Optional[float]:
    """Return p / p_atm, or None if the sample is not usable."""
    try:
        p = float(pressure)
        atm = float(p_atm)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(p) or not math.isfinite(atm) or atm <= 0.0 or p <= 0.0:
        return None
    return p / atm


def primary_shock_at_probe(
    pressure: float,
    p_atm: float,
    *,
    ratio: float = PRIMARY_SHOCK_COMPRESSION_RATIO,
) -> bool:
    """True when the primary shock, not a weak precursor, is at the probe.

    The existing watchdog probe already sits at R_handoff. A trailing
    positive-pressure plateau at ~1.4 atm does not satisfy this test; a
    blast front does. This is a dimensionless compression, not a kPa gate.
    """
    value = primary_shock_compression_ratio(pressure, p_atm)
    if value is None:
        return False
    try:
        need = float(ratio)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(need) or need <= 1.0:
        return False
    return value >= need


def primary_shock_arrival_time(
    times: Sequence[Any],
    pressures: Sequence[Any],
    p_atm: float,
    *,
    ratio: float = PRIMARY_SHOCK_COMPRESSION_RATIO,
) -> Optional[float]:
    """First sample time at which ``primary_shock_at_probe`` is true."""
    for raw_t, raw_p in zip(times, pressures):
        try:
            t = float(raw_t)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(t):
            continue
        if primary_shock_at_probe(raw_p, p_atm, ratio=ratio):
            return t
    return None


def leading_primary_front_radius_m(
    radii: Iterable[Any],
    pressures: Iterable[Any],
    p_atm: float,
    *,
    ratio: float = PRIMARY_SHOCK_COMPRESSION_RATIO,
) -> Optional[float]:
    """Outermost radius where the primary-shock compression is present.

    Walks from the far field inward. Used to audit a snapshot; not a
    per-step field scan.
    """
    pairs = []
    for raw_r, raw_p in zip(radii, pressures):
        try:
            r = float(raw_r)
            p = float(raw_p)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(r) or not math.isfinite(p):
            continue
        pairs.append((r, p))
    if not pairs:
        return None
    pairs.sort(key=lambda item: item[0])
    front = None
    for r, p in pairs:
        if primary_shock_at_probe(p, p_atm, ratio=ratio):
            front = r
    return front


def uses_remap_handoff(inputs: Any) -> bool:
    """True when a 1D remap precursor should stop at R_handoff."""
    if not bool(getattr(inputs, "remap_for_2d", False)):
        return False
    mode = str(getattr(inputs, "stop_mode", "") or "").strip().lower()
    right = str(getattr(inputs, "right_boundary", "") or "").strip().lower()
    if right in ("reflect", "reflecting"):
        return False
    if mode in ("reflect", "reflecting", "end_time"):
        return False
    return True


def handoff_plan(
    r_stop: float,
    dr_1d: float,
    *,
    buffer_cells: int = REMAP_FRONT_BUFFER_CELLS_1D,
    source_1d_case: str = "",
    configured_domain_radius_m: Optional[float] = None,
    max_cfl: float = 0.5,
) -> Dict[str, Any]:
    r_h = handoff_radius_m(r_stop, dr_1d, buffer_cells, max_cfl=max_cfl)
    margin = pre_arrival_margin_m(dr_1d, max_cfl=max_cfl)
    domain = (
        float(configured_domain_radius_m)
        if configured_domain_radius_m is not None
        else float(r_stop)
    )
    return {
        "configured_domain_radius_m": float(domain),
        "source_domain_radius_m": float(domain),
        "remap_radius_m": float(domain),
        "requested_stop_radius_m": float(r_stop),
        "dr_1d_m": float(dr_1d),
        "max_cfl": float(max_cfl),
        "pre_arrival_margin_m": float(margin),
        "remap_front_buffer_cells": int(buffer_cells),
        "physical_buffer_m": float(margin),
        "handoff_radius_m": float(r_h),
        "handoff_rule": HANDOFF_RULE,
        "handoff_criterion": HANDOFF_CRITERION,
        "source_1d_case": str(source_1d_case or ""),
        "handoff_time_s": None,
        "target_2d_case": "",
        "hob_m": None,
        "charge_center": None,
        "actual_remap_geometry": None,
    }


def handoff_path(case_dir: str) -> str:
    return os.path.join(case_dir or "", HANDOFF_FILENAME)


def write_handoff_metadata(case_dir: str, payload: Dict[str, Any]) -> str:
    path = handoff_path(case_dir)
    os.makedirs(case_dir or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path


def read_handoff_metadata(case_dir: str) -> Optional[Dict[str, Any]]:
    path = handoff_path(case_dir)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError, TypeError):
        return None
    return data if isinstance(data, dict) else None


def merge_target_handoff(
    source: Optional[Dict[str, Any]],
    *,
    target_2d_case: str = "",
    hob_m: Optional[float] = None,
    charge_center: Optional[Any] = None,
    actual_remap_geometry: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    payload = dict(source or {})
    if target_2d_case:
        payload["target_2d_case"] = str(target_2d_case)
    if hob_m is not None:
        payload["hob_m"] = float(hob_m)
    if charge_center is not None:
        payload["charge_center"] = list(charge_center)
    if actual_remap_geometry is not None:
        payload["actual_remap_geometry"] = dict(actual_remap_geometry)
    return payload
