"""Generate, initialize, and run one separate Stage 2 comparison case.

Does not touch hemi_ref_L4 or hemi_ref_L4_inspect. Refuses to overwrite a case
that already has a solver log. blastFoam is started only after stopAt is endTime.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import replace

from generator_2d import Generator2D
from models_2d import CaseInputs2D
from physical_charge_geometry import physical_charge_geometry
from wsl_runtime import run_wsl_command

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"


def _labels(path: str):
    text = open(path, encoding="utf-8", errors="replace").read()
    start = re.search(r"\n(\d+)\s*\n\(", text)
    values = []
    for line in text[start.end():].splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(int(stripped))
    return values


def _counts(case: str) -> dict:
    rows = {}
    for name in os.listdir(case):
        level_path = os.path.join(case, name, "polyMesh", "cellLevel")
        if not os.path.isfile(level_path):
            continue
        try:
            key = float(name)
        except ValueError:
            continue
        levels = _labels(level_path)
        hist = {}
        for level in levels:
            hist[str(level)] = hist.get(str(level), 0) + 1
        rows[f"{key:.8g}"] = {"cells": len(levels), "levels": hist}
    return rows


def build(name: str, **overrides):
    base = replace(CaseInputs2D(), charge_shape="Hemisphere", mass_kg=1.0, rho_charge=1630.0)
    charge = physical_charge_geometry(base)
    diameter = 2.0 * charge.radius_m
    cell_override = overrides.pop("cell_size", diameter / 10.0)
    extent_override = overrides.pop("extent", 2.0 * diameter)
    cell = diameter if cell_override is None else float(cell_override)
    extent = (4.0 * diameter) if extent_override is None else float(extent_override)
    inputs = replace(
        base,
        height_of_burst=0.0,
        detonation_height=0.0,
        radius=extent,
        height=extent,
        cell_size=cell,
        mesh_mode="Dynamic Mesh (AMR)",
        charge_seed_mode="Manual",
        charge_refinement_level=4,
        dyn_refine_max=4,
        partial_cell_initialization=False,
        cores=1,
        end_time_s=float(overrides.pop("end_time_s", 1.0e-5)),
        write_interval_time=float(overrides.pop("write_interval_time", 2.0e-6)),
        **overrides,
    )
    case = os.path.join(ROOT, name)
    if os.path.isfile(os.path.join(case, "log.blastFoam")):
        raise SystemExit(f"refusing to overwrite {case}")
    os.makedirs(ROOT, exist_ok=True)
    Generator2D(ROOT).generate(name, inputs)
    return case, inputs, charge


SPECS = {
    "hemi_keep_seed": {
        "end_time_s": 1.2e-5,
        "write_interval_time": 2.0e-6,
        "begin_unrefine": 1.0e-5,
        "timeout_s": 900,
    },
    "hemi_base_eq_d": {
        "cell_size": None,
        "extent": None,
        "end_time_s": 5.0e-6,
        "write_interval_time": 1.0e-6,
        "timeout_s": 900,
    },
    "hemi_hold_band": {
        "end_time_s": 2.0e-5,
        "write_interval_time": 5.0e-6,
        "begin_unrefine": 5.0e-6,
        "lower_refine_threshold": 1.5,
        "unrefine_threshold": 1.0,
        "timeout_s": 1500,
    },
    "hemi_domain_4d": {
        "extent": None,
        "end_time_s": 2.0e-5,
        "write_interval_time": 5.0e-6,
        "timeout_s": 1500,
    },
    "hemi_buffer_6": {
        "end_time_s": 1.0e-5,
        "write_interval_time": 1.0e-5,
        "n_buffer_layers_dynamic": 6,
        "timeout_s": 600,
    },
    "hemi_interval_12": {
        "end_time_s": 1.0e-5,
        "write_interval_time": 1.0e-5,
        "refine_interval": 12,
        "unrefine_interval": 12,
        "timeout_s": 600,
    },
    "hemi_interval_12_long": {
        "end_time_s": 4.0e-5,
        "write_interval_time": 1.0e-5,
        "refine_interval": 12,
        "unrefine_interval": 12,
        "timeout_s": 2400,
    },
    "hemi_domain_4d_long": {
        "extent": None,
        "end_time_s": 4.0e-5,
        "write_interval_time": 5.0e-6,
        "timeout_s": 2400,
    },
}


def main() -> int:
    name = sys.argv[1]
    spec = dict(SPECS[name])
    timeout_s = float(spec.pop("timeout_s", 900))
    case, inputs, charge = build(name, **spec)
    control = open(os.path.join(case, "system", "controlDict"), encoding="utf-8").read()
    dynamic = open(os.path.join(case, "constant", "dynamicMeshDict"), encoding="utf-8").read()
    if "stopAt endTime;" not in control:
        print(json.dumps({"case": case, "blocked": "stopAt is not endTime"}))
        return 2
    command = Generator2D(ROOT).initialization_command(inputs)
    started = time.perf_counter()
    init = run_wsl_command(case, command + " && postProcess -func writeCellVolumes", timeout_s=900)
    report_init_s = time.perf_counter() - started
    report = {
        "case": case,
        "radius_m": charge.radius_m,
        "domain_m": inputs.radius,
        "cell_m": inputs.cell_size,
        "end_time_s": inputs.end_time_s,
        "begin_unrefine": inputs.begin_unrefine,
        "lower_refine": inputs.lower_refine_threshold,
        "unrefine": inputs.unrefine_threshold,
        "stop_at_endTime": True,
        "begin_line": "beginUnrefine" in dynamic,
        "init_ok": init.ok,
        "init_exit": init.exit_code,
        "init_wall_s": round(report_init_s, 2),
    }
    if not init.ok:
        report["tail"] = ((init.stdout or "") + (init.stderr or ""))[-1500:]
        print(json.dumps(report, indent=2))
        return 1
    report["after_init"] = _counts(case)
    started = time.perf_counter()
    solve = run_wsl_command(
        case,
        "blastFoam > log.blastFoam 2>&1",
        timeout_s=timeout_s,
    )
    report["solve_wall_s"] = round(time.perf_counter() - started, 2)
    report["solve_ok"] = solve.ok
    report["solve_exit"] = solve.exit_code
    report["times"] = _counts(case)
    if not solve.ok:
        report["solve_tail"] = ((solve.stdout or "") + (solve.stderr or ""))[-1500:]
    print(json.dumps(report, indent=2))
    return 0 if solve.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
