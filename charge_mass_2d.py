"""Charge mass from an initialized 2D wedge, without rescaling density.

OpenFOAM cell volumes are the mesh sector. The full-charge figure multiplies
by the wedge revolution factor. That figure is still the straight-wedge
volume, which is smaller than the Euclidean charge used to set the radius.
"""
from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, Optional

import numpy as np

from generator_2d import WEDGE_HALF_ANGLE_DEG
from remap_snapshot_1d import _parse_internal_field

HALF_RAD = math.radians(float(WEDGE_HALF_ANGLE_DEG))
REVOLUTION_FACTOR = 360.0 / (2.0 * float(WEDGE_HALF_ANGLE_DEG))
# Full-revolution straight wedge over a circular revolution.
WEDGE_TO_CIRCULAR = math.sin(HALF_RAD) * math.cos(HALF_RAD) / HALF_RAD


def measure_jwl_charge(
    case_dir: str,
    *,
    prescribed_density: float,
    requested_mass: float,
    base_mesh_mass: Optional[float] = None,
    base_mesh_cells: Optional[int] = None,
    cell_size: Optional[float] = None,
    height_of_burst: Optional[float] = None,
) -> Dict[str, Any]:
    """Sum alpha.c4 * rho.c4 * sector volume on the mesh that exists now."""
    zero = os.path.join(case_dir, "0")
    alpha = _field(os.path.join(zero, "alpha.c4"))
    count = int(alpha.shape[0])
    rho = _field(os.path.join(zero, "rho.c4"), count)
    volume = _field(os.path.join(zero, "V"), count)
    active = alpha > 1.0e-12
    sector_volume = float(np.sum(alpha * volume))
    sector_mass = float(np.sum(alpha * rho * volume))
    represented = sector_mass * REVOLUTION_FACTOR
    requested = float(requested_mass)
    field_density = float(np.max(rho[active])) if np.any(active) else float(np.max(rho))
    field_density_min = float(np.min(rho[active])) if np.any(active) else field_density
    return {
        "basis": "measured-after-initialization",
        "prescribed_density_kg_m3": float(prescribed_density),
        "field_density_min_kg_m3": field_density_min,
        "field_density_max_kg_m3": field_density,
        "density_matches_prescribed": abs(field_density - float(prescribed_density)) <= 1.0e-6
        and abs(field_density_min - float(prescribed_density)) <= 1.0e-6,
        "requested_mass_kg": requested,
        "euclidean_volume_m3": requested / float(prescribed_density),
        "euclidean_mass_kg": requested,
        "sector_volume_m3": sector_volume,
        "sector_mass_kg": sector_mass,
        "revolution_factor": REVOLUTION_FACTOR,
        "wedge_to_circular": WEDGE_TO_CIRCULAR,
        "represented_mass_kg": represented,
        "mass_discrepancy": represented / requested - 1.0 if requested else 0.0,
        "base_mesh_represented_mass_kg": base_mesh_mass,
        "base_mesh_discrepancy": (
            None if not base_mesh_mass or not requested else base_mesh_mass / requested - 1.0
        ),
        "base_mesh_cells": base_mesh_cells,
        "initialized_cells": int(np.count_nonzero(active)),
        "cell_size_m": cell_size,
        "height_of_burst_m": height_of_burst,
        "note": (
            "Base-mesh mass counts centres on the unrefined mesh. "
            "Represented mass sums alpha.c4, rho.c4 and the sector volumes "
            "written after initialization, then multiplies by the wedge factor. "
            "Density is not rescaled."
        ),
    }


def record_measured_charge(case_dir: str, stats: Dict[str, Any]) -> None:
    path = os.path.join(case_dir, "case_2d.json")
    data: Dict[str, Any] = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    data["charge_mass_measured"] = stats
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def read_measured_charge(case_dir: str) -> Optional[Dict[str, Any]]:
    path = os.path.join(case_dir or "", "case_2d.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    stats = data.get("charge_mass_measured")
    return stats if isinstance(stats, dict) else None


def format_measured_notice(stats: Dict[str, Any]) -> str:
    base = stats.get("base_mesh_represented_mass_kg")
    base_text = ""
    if base is not None:
        base_pct = 100.0 * float(stats.get("base_mesh_discrepancy") or 0.0)
        cells = stats.get("base_mesh_cells")
        cell_text = f" in {int(cells)} cells" if cells is not None else ""
        base_text = (
            f"The base mesh would represent {float(base):.4g} kg "
            f"({base_pct:+.2f}%){cell_text}. "
        )
    density = float(stats["prescribed_density_kg_m3"])
    return (
        f"Charge density stays {density:.4g} kg/m³. "
        f"Requested mass is {float(stats['requested_mass_kg']):.4g} kg. "
        f"{base_text}"
        f"After initialization the mesh represents "
        f"{float(stats['represented_mass_kg']):.4g} kg "
        f"({100.0 * float(stats['mass_discrepancy']):+.2f}%). "
        f"Mesh-sector mass is {float(stats['sector_mass_kg']):.4g} kg; "
        f"the full-charge figure multiplies by {float(stats['revolution_factor']):.4g}."
    )


def _field(path: str, count: Optional[int] = None) -> np.ndarray:
    array, uniform = _parse_internal_field(path, is_vector=False)
    if array is not None:
        values = np.asarray(array, dtype=float)
        if count is not None and values.shape != (count,):
            raise RuntimeError(f"{path} has {values.shape[0]} values, expected {count}")
        return values
    if uniform is None:
        raise RuntimeError(path)
    if count is None:
        return np.asarray([float(uniform)], dtype=float)
    return np.full(count, float(uniform), dtype=float)
