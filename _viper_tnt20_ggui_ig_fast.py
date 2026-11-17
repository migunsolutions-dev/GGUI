"""Timed 1D IG rerun of the VIPER window case with the new 1D speed settings."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from models import (
    BOUNDARY_1D_TERMINATE,
    CaseInputs1D,
    RUN_MODE_TERMINATE,
    SOURCE_MODEL_IG,
)
from viper_compare.ggui_run import generate_and_run

OUT = Path(r"C:\VIPER_COMPARE\20261117_tnt20_20m\ggui_ig_fast")
GAUGES = (2.0, 5.0, 8.0, 10.0, 15.0, 18.0)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    inputs = CaseInputs1D(
        radius=20.0,
        cell_size=0.005,
        p_atm=101325.0,
        t_atm=288.0,
        mass_kg=20.0,
        rho_charge=1600.0,
        energy_j_per_kg=4.52e6,
        material_props={
            "rho": 1600.0,
            "A": 371.2e9,
            "B": 3.23e9,
            "R1": 4.15,
            "R2": 0.95,
            "omega": 0.30,
            "E0": 4.52e6,
        },
        max_cfl=0.50,
        end_time_s=0.12,
        write_interval_s=0.0,
        n_probes=200,
        probe_write_interval_steps=25,
        wedge_angle_deg=15.0,
        cone_half_angle_deg=12.0,
        axis_epsilon=0.10,
        right_boundary=BOUNDARY_1D_TERMINATE,
        probe_fields=("p", "impulse"),
        enable_impulse=True,
        gauge_locations=tuple((r, f"G1D_R{r:.0f}") for r in GAUGES),
        material_name="TNT",
        stop_mode=RUN_MODE_TERMINATE,
        stop_radius_m=20.0,
        remap_for_2d=False,
        source_model=SOURCE_MODEL_IG,
    )
    result = generate_and_run(
        prefix="TNT20_IGfast",
        inputs=inputs,
        log_dir=str(OUT),
        watchdog=True,
    )
    (OUT / "run_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)
    return 0 if result.get("returncode") == 0 and not result.get("crashed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
