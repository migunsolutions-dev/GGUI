"""Parallel check: balance off must not distribute; balance on is a crash probe.

The balance-on run is a reproducer attempt. A crash there is evidence. A clean
run leaves the clearGeom/findCell explanation as a source hypothesis, not a
reproduced root cause. Disabling balance is not treated as a fix.
"""
from __future__ import annotations

import json
import os
import sys

from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from axisymmetric_2d import DYNAMIC_MESH
from charge_seed_plan import SEED_MODE_OFF
from execution_plan import ExecutionIntent, build_execution_plan
from generator_2d import Generator2D
from models import SOURCE_MODEL_IG
from models_2d import CaseInputs2D, ProbePoint2D
from wsl_runtime import run_wsl_command

ROOT = os.path.join(os.environ.get("TEMP", "."), "ggui_balance_check")


def _case(name, balance):
    inputs = replace(
        CaseInputs2D(),
        source_model=SOURCE_MODEL_IG,
        initialization_source="Direct Charge",
        mesh_mode=DYNAMIC_MESH,
        cell_size=0.015,
        radius=0.18,
        height=0.24,
        height_of_burst=0.12,
        mass_kg=1.0,
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        charge_seed_mode=SEED_MODE_OFF,
        charge_refinement_level=0,
        enable_balancing=balance,
        cores=2,
        end_time_s=8.0e-5,
        write_interval_time=4.0e-5,
        probes=(ProbePoint2D("P1", 0.10, 0.16),),
    )
    gen = Generator2D(ROOT)
    case = gen.generate(name, inputs)
    init = run_wsl_command(case, gen.initialization_command(inputs), timeout_s=180)
    plan = build_execution_plan(case, 2, ExecutionIntent.INITIALIZED_SOLVER_RUN)
    solved = run_wsl_command(case, plan.command, timeout_s=180) if init.ok else None
    dynamic = open(os.path.join(case, "constant", "dynamicMeshDict"), encoding="utf-8").read()
    log_path = os.path.join(case, "log.blastFoam")
    log = ""
    if os.path.isfile(log_path):
        log = open(log_path, encoding="utf-8", errors="replace").read()
    text = log + "\n" + ((solved.stderr or "") if solved else "") + "\n" + ((solved.stdout or "") if solved else "")
    return {
        "name": name,
        "balance_requested": balance,
        "dict_has_balance_no": "balance no;" in dynamic,
        "dict_has_balance_yes": "balance yes;" in dynamic,
        "init_ok": init.ok,
        "solver_exit": None if solved is None else solved.exit_code,
        "mapping_the_fields": "Mapping the fields" in text,
        "maximum_imbalance": "Maximum imbalance" in text,
        "signal": "signal 11" in text.lower() or "segmentation" in text.lower(),
        "probes_update": "probes: updateMesh" in text or "probes::updateMesh" in text,
        "tail": text[-700:],
    }


def main():
    os.makedirs(ROOT, exist_ok=True)
    rows = [_case("balance_off", False), _case("balance_on", True)]
    out = os.path.join(ROOT, "balance_check.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=2)
    for row in rows:
        print(json.dumps({k: v for k, v in row.items() if k != "tail"}))
        if row["signal"] or not row["init_ok"] or row["solver_exit"] not in (0, None):
            print(row["tail"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
