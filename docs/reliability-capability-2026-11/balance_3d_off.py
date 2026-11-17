"""Parallel 3D AMR check that balance off is an explicit loadBalance block.

The run is new, under the temp directory. It does not modify existing cases.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from execution_plan import ExecutionIntent, build_execution_plan
from generator_3d import Generator3D
from test_validation_3d_mesh_amr import _case
from wsl_runtime import run_wsl_command

ROOT = os.path.join(os.environ.get("TEMP", "."), "ggui_balance_3d")


def main() -> int:
    os.makedirs(ROOT, exist_ok=True)
    inputs = _case(
        min_point=(-0.4, -0.4, -0.4),
        max_point=(0.4, 0.4, 0.4),
        cell_size=0.1,
        charge_center=(0.05, 0.05, 0.05),
        mass_kg=5.0,
        rho_charge=1601.0,
        material_name="C4",
        energy_j_per_kg=4.5e6,
        enable_dyn_refine=True,
        charge_seed_mode="Off",
        charge_refinement_level=0,
        charge_outer_refine_enable=False,
        enable_balancing=False,
        cores=2,
        end_time_s=5.0e-5,
        write_interval_steps=20,
        dyn_refine_max=1,
    )
    case = Generator3D(ROOT).generate("balance_off2", inputs)
    dynamic = open(os.path.join(case, "constant", "dynamicMeshDict"), encoding="utf-8").read()
    init_cmd = (
        "blockMesh && snappyHexMesh -overwrite && "
        "addEmptyPatch internalPatch internal -overwrite && "
        "rm -rf 0 && cp -r 0.orig 0 && changeDictionary && "
        "setFields && bash ./check_alpha_c4.sh && checkMesh"
    )
    init = run_wsl_command(case, init_cmd, timeout_s=300)
    report = {
        "case": case,
        "balance_no": "balance no;" in dynamic,
        "balance_yes": "balance yes;" in dynamic,
        "enableBalancing_key": "enableBalancing" in dynamic,
        "init_ok": init.ok,
        "init_exit": init.exit_code,
    }
    if not init.ok:
        report["init_tail"] = ((init.stdout or "") + "\n" + (init.stderr or ""))[-1500:]
        print(json.dumps(report, indent=2))
        return 1
    plan = build_execution_plan(case, 2, ExecutionIntent.INITIALIZED_SOLVER_RUN)
    solved = run_wsl_command(case, plan.command, timeout_s=240)
    log_path = os.path.join(case, "log.blastFoam")
    log = open(log_path, encoding="utf-8", errors="replace").read() if os.path.isfile(log_path) else ""
    text = log + "\n" + (solved.stdout or "") + "\n" + (solved.stderr or "")
    report.update(
        solver_exit=solved.exit_code,
        refined="Refined from" in text or "Selected" in text and "refinement" in text,
        maximum_imbalance="Maximum imbalance" in text,
        mapping="Mapping the fields" in text,
        signal="signal 11" in text.lower() or "segmentation" in text.lower(),
        foam_fatal="FOAM FATAL" in text,
    )
    print(json.dumps(report, indent=2))
    if report["maximum_imbalance"] or report["mapping"] or not report["balance_no"]:
        print(text[-800:])
        return 1
    return 0 if solved.exit_code == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
