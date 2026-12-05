"""Represented mass of a 3D hemisphere at two cell sizes.

The dictionaries come from Generator3D. The run is blockMesh and
setRefinedFields -noRefine, the fixed-mesh placement command. It does not
start blastFoam and it does not modify hemi3d_ground_clip or hemi3d_clip_probe.

hemi3d_mass_dx002 and hemi3d_mass_dx001 place the centre on reflecting minZ.
hemi3d_clip_dx001 is the same mesh with the centre moved to the interior and
the normal kept, so cells exist on both sides of the plane. That interior
case is not a GUI-legal setup.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from generator_3d import Generator3D
from physical_charge_geometry import physical_charge_geometry
from test_3d_correctness import case
from wsl_runtime import run_wsl_command

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
REPORT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage2_hemi3d_mass.json")
GROUND = (0.1, 0.1, 0.0)
INTERIOR = (0.2, 0.2, 0.2)
NORMAL = (0.0, 0.0, 1.0)
INIT = (
    "blockMesh > log.blockMesh 2>&1 && rm -rf 0 && cp -r 0.orig 0 && "
    "setRefinedFields -noRefine > log.setRefinedFields 2>&1 && "
    "postProcess -func writeCellVolumes -time 0 > log.writeCellVolumes 2>&1 && "
    "postProcess -func writeCellCentres -time 0 > log.writeCellCentres 2>&1"
)


def ground_inputs(cell: float):
    return case(
        charge_shape="Hemisphere",
        charge_center=GROUND,
        min_point=(0.0, 0.0, 0.0),
        max_point=(0.4, 0.4, 0.4),
        cell_size=cell,
        mass_kg=1.0,
        rho_charge=1630.0,
        material_name="TNT",
        energy_j_per_kg=4.29e6,
        boundaries={"minZ": "Reflecting"},
        charge_outer_refine_enable=False,
        charge_seed_mode="Off",
        enable_dyn_refine=False,
        enable_local_refinement=False,
        enable_obstacle_refine=False,
    )


def _listed(text: str, kind: str):
    uniform = re.search(r"internalField\s+uniform\s+([^;]+);", text)
    if uniform and kind == "scalar":
        return ("uniform", float(uniform.group(1).split()[0]))
    if kind == "scalar":
        match = re.search(
            r"internalField\s+nonuniform\s+List<scalar>\s+(\d+)\s+\((.*?)\)",
            text,
            re.S,
        )
        if not match:
            return ("missing", None)
        return ("nonuniform", [float(part) for part in match.group(2).split()])
    match = re.search(r"internalField\s+nonuniform\s+List<vector>\s+(\d+)", text)
    if not match:
        return ("missing", None)
    body = text[match.end() :]
    values = []
    for line in body.splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped.startswith("(") and any(character.isdigit() for character in stripped):
            values.append(tuple(float(part) for part in stripped.strip("()").split()))
    return ("nonuniform", values)


def _read(path: str, kind: str):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return _listed(handle.read(), kind)


def measure(case_dir: str, centre: tuple[float, float, float], radius: float) -> dict:
    alpha_kind, alpha = _read(os.path.join(case_dir, "0", "alpha.c4"), "scalar")
    rho_kind, rho = _read(os.path.join(case_dir, "0", "rho.c4"), "scalar")
    volume_kind, volume = _read(os.path.join(case_dir, "0", "V"), "scalar")
    centre_kind, centres = _read(os.path.join(case_dir, "0", "C"), "vector")
    report = {
        "alpha": alpha_kind,
        "rho": rho_kind,
        "volume": volume_kind,
        "centres": centre_kind,
    }
    if alpha_kind != "nonuniform" or volume_kind != "nonuniform" or centre_kind != "nonuniform":
        return report
    if not (len(alpha) == len(volume) == len(centres)):
        report["length_mismatch"] = [len(alpha), len(volume), len(centres)]
        return report
    rho_values = [rho] * len(alpha) if rho_kind == "uniform" else rho
    charge_mass = 0.0
    charge_cells = 0
    rho_min = None
    rho_max = None
    below = 0
    ball = 0
    ball_below = 0
    cx, cy, cz = centre
    nx, ny, nz = NORMAL
    radius2 = radius * radius
    for aval, rval, vol, (x, y, z) in zip(alpha, rho_values, volume, centres):
        q = (x - cx, y - cy, z - cz)
        above = q[0] * nx + q[1] * ny + q[2] * nz
        inside = q[0] * q[0] + q[1] * q[1] + q[2] * q[2] <= radius2 + 1.0e-12
        if inside:
            ball += 1
            if above < -1.0e-8:
                ball_below += 1
        if aval > 1.0e-8:
            charge_cells += 1
            charge_mass += aval * rval * vol
            rho_min = rval if rho_min is None else min(rho_min, rval)
            rho_max = rval if rho_max is None else max(rho_max, rval)
            if above < -1.0e-8:
                below += 1
    log_path = os.path.join(case_dir, "log.setRefinedFields")
    log_text = open(log_path, encoding="utf-8", errors="replace").read() if os.path.isfile(log_path) else ""
    warned = re.search(r"set mass is ([0-9.eE+-]+), ([0-9.eE+-]+)% different", log_text)
    selected = re.search(r"Selected (\d+) cells", log_text)
    volume_line = re.search(r"Set volume of cell: ([0-9.eE+-]+)", log_text)
    report.update(
        {
            "cells": len(alpha),
            "charge_cells": charge_cells,
            "represented_mass_kg": charge_mass,
            "mass_error": charge_mass - 1.0,
            "rho_min": rho_min,
            "rho_max": rho_max,
            "charge_cells_below_plane": below,
            "cell_centres_inside_ball": ball,
            "cell_centres_inside_ball_below_plane": ball_below,
            "solver_selected_cells": int(selected.group(1)) if selected else None,
            "solver_set_volume_m3": float(volume_line.group(1)) if volume_line else None,
            "solver_set_mass_kg": float(warned.group(1)) if warned else None,
            "solver_mass_warning_percent": float(warned.group(2)) if warned else None,
        }
    )
    return report


def initialize(case_dir: str) -> dict:
    result = run_wsl_command(case_dir, INIT, timeout_s=900)
    tail = ((result.stdout or "") + "\n" + (result.stderr or ""))[-1500:]
    return {"ok": bool(result.ok), "exit_code": result.exit_code, "tail": tail}


def main() -> int:
    radius = physical_charge_geometry(ground_inputs(0.05)).radius_m
    if "--measure" in sys.argv:
        report = {"radius_m": radius, "density_kg_m3": 1630.0, "requested_mass_kg": 1.0, "cases": []}
        for name, centre, interior in (
            ("hemi3d_mass_dx002", GROUND, False),
            ("hemi3d_mass_dx001", GROUND, False),
            ("hemi3d_clip_dx001", INTERIOR, True),
        ):
            item = {
                "name": name,
                "gui_legal": not interior,
                "centre": list(centre),
                "normal": list(NORMAL),
                "measure": measure(os.path.join(ROOT, name), centre, radius),
            }
            report["cases"].append(item)
        destination = REPORT
        if "--report" in sys.argv:
            destination = sys.argv[sys.argv.index("--report") + 1]
        open(destination, "w", encoding="utf-8").write(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))
        return 0
    jobs = []
    for name, cell in (("hemi3d_mass_dx002", 0.02), ("hemi3d_mass_dx001", 0.01)):
        path = os.path.join(ROOT, name)
        if os.path.exists(path):
            raise SystemExit(f"refusing to overwrite {path}")
        case_dir = Generator3D(ROOT).generate(name, ground_inputs(cell))
        fields = open(os.path.join(case_dir, "system", "setFieldsDict"), encoding="utf-8").read()
        if "hemisphericalMassToCell" not in fields or "normal (0 0 1);" not in fields:
            raise SystemExit(f"{name} did not write the half-space selector")
        jobs.append((name, case_dir, GROUND, False))
    clip_name = "hemi3d_clip_dx001"
    clip_path = os.path.join(ROOT, clip_name)
    if os.path.exists(clip_path):
        raise SystemExit(f"refusing to overwrite {clip_path}")
    source = os.path.join(ROOT, "hemi3d_mass_dx001")
    shutil.copytree(source, clip_path)
    fields_path = os.path.join(clip_path, "system", "setFieldsDict")
    fields = open(fields_path, encoding="utf-8").read()
    fields = fields.replace("centre (0.1 0.1 0.0);", "centre (0.2 0.2 0.2);")
    if fields.count("centre (0.2 0.2 0.2);") != 2:
        raise SystemExit("interior centre was not written on both the region and the backup")
    open(fields_path, "w", encoding="utf-8", newline="\n").write(fields)
    jobs.append((clip_name, clip_path, INTERIOR, True))

    report = {"radius_m": radius, "density_kg_m3": 1630.0, "requested_mass_kg": 1.0, "cases": []}
    for name, case_dir, centre, interior in jobs:
        print(f"init {name}", flush=True)
        init = initialize(case_dir)
        item = {
            "name": name,
            "gui_legal": not interior,
            "centre": list(centre),
            "normal": list(NORMAL),
            "init": {key: init[key] for key in ("ok", "exit_code")},
        }
        if not init["ok"]:
            item["init"]["tail"] = init["tail"]
            report["cases"].append(item)
            open(REPORT, "w", encoding="utf-8").write(json.dumps(report, indent=2))
            print(json.dumps(item, indent=2))
            return 1
        item["measure"] = measure(case_dir, centre, radius)
        report["cases"].append(item)
        open(REPORT, "w", encoding="utf-8").write(json.dumps(report, indent=2))
        print(json.dumps(item["measure"], indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
