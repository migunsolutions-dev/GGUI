"""Generate and run a 1D blastFoam case matching VIPER TEST.json params_1d."""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from models import BOUNDARY_1D_TERMINATE, CaseInputs1D, RUN_MODE_TERMINATE
from simulation_service import SimulationService
from wsl_runtime import build_case_command_argv

OUT = os.path.join(ROOT, "_viper_compare")
os.makedirs(OUT, exist_ok=True)

WORK = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work"
BASHRC = "/opt/openfoam9/etc/bashrc"


def log(msg: str) -> None:
    line = f"{datetime.now().strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(os.path.join(OUT, "ggui_1d.log"), "a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def main() -> int:
    # Match TEST.json params_1d (VIPER 1.31 run at 20:51).
    inputs = CaseInputs1D(
        radius=1.5,
        cell_size=0.01,
        p_atm=101325.0,
        t_atm=288.0,
        mass_kg=25.0,
        rho_charge=1600.0,
        energy_j_per_kg=4.52e6,
        material_props={
            "rho": 1600.0,
            "A": 371.2e9,
            "B": 3.231e9,
            "R1": 4.15,
            "R2": 0.95,
            "omega": 0.30,
            "E0": 4.52e6,
        },
        max_cfl=0.5,
        end_time_s=0.002,
        write_interval_s=0.0,
        n_probes=50,
        probe_write_interval_steps=1,
        right_boundary=BOUNDARY_1D_TERMINATE,
        material_name="Custom",
        stop_mode=RUN_MODE_TERMINATE,
        remap_for_2d=False,
        gauge_locations=(
            (0.50, "r0.50"),
            (0.80, "r0.80"),
            (1.00, "r1.00"),
            (1.20, "r1.20"),
            (1.40, "r1.40"),
        ),
    )
    svc = SimulationService(base_projects_path=WORK, openfoam_bashrc=BASHRC)
    name = svc.make_case_name("Case_1D_viperMatch")
    log(f"Generating {name}")
    t0 = time.perf_counter()
    case_dir = svc.generate_case(name, inputs)
    log(f"generated in {time.perf_counter() - t0:.1f}s -> {case_dir}")

    argv, mapped, safe = build_case_command_argv(
        case_dir,
        "set -o pipefail; sed -i 's/\\r$//' Allrun Allclean 2>/dev/null || true; "
        "chmod +x Allrun Allclean 2>/dev/null || true; bash ./Allrun",
        openfoam_bashrc=BASHRC,
    )
    log(f"Starting blastFoam 1D Allrun ({mapped.linux_path})")
    log(safe)
    import subprocess

    t1 = time.perf_counter()
    proc = subprocess.run(argv, check=False)
    wall = time.perf_counter() - t1
    log(f"Allrun rc={proc.returncode} wall={wall:.1f}s")

    payload = {
        "case_dir": case_dir,
        "name": name,
        "rc": proc.returncode,
        "wall_s": wall,
        "params": {
            "mass_kg": 25.0,
            "rho": 1600.0,
            "energy": 4.52e6,
            "radius": 1.5,
            "dx": 0.01,
            "cfl": 0.5,
        },
    }
    with open(os.path.join(OUT, "ggui_1d_result.json"), "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    return 0 if proc.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
