"""Separate the wedge-factor discrepancy from the stair-step discrepancy."""
from __future__ import annotations

import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from charge_mass_2d import REVOLUTION_FACTOR, WEDGE_TO_CIRCULAR
from remap_snapshot_1d import _parse_internal_field

CASE = (
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run"
    r"\Work\_ggui_stage1_verify\Case_2D_20261109_144558"
)


def _values(path):
    array, uniform = _parse_internal_field(path, is_vector=False)
    if array is not None:
        return np.asarray(array, dtype=float)
    return np.asarray([float(uniform)], dtype=float)


def main() -> None:
    rho = _values(os.path.join(CASE, "0", "rho"))
    volume = _values(os.path.join(CASE, "0", "V"))
    air = float(np.min(rho))
    charge = rho - air
    # Charge portion of a linear mixture: (rho - rho_air) / (rho_charge - rho_air).
    fraction = charge / (1630.0 - air)
    sector_volume = float(np.sum(np.clip(fraction, 0.0, 1.0) * volume))
    sector_mass = float(np.sum(np.clip(fraction, 0.0, 1.0) * 1630.0 * volume))
    full_mass = sector_mass * REVOLUTION_FACTOR
    euclidean = 1.0 / 1630.0
    print(
        json.dumps(
            {
                "euclidean_volume_m3": euclidean,
                "euclidean_mass_kg": 1.0,
                "sector_volume_m3": sector_volume,
                "sector_mass_kg": sector_mass,
                "revolution_factor": REVOLUTION_FACTOR,
                "full_charge_mass_kg": full_mass,
                "full_versus_requested": full_mass - 1.0,
                "wedge_to_circular": WEDGE_TO_CIRCULAR,
                "wedge_only_mass_kg": WEDGE_TO_CIRCULAR,
                "rho_max": float(np.max(rho)),
                "rho_min": air,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
