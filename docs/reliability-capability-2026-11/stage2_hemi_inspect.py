"""Create and initialize a separate inspection case. Does not run blastFoam."""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import replace

from generator_2d import Generator2D
from models_2d import CaseInputs2D
from physical_charge_geometry import physical_charge_geometry
from wsl_runtime import run_wsl_command

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
NAME = "hemi_ref_L4_inspect"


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


def _write_cell_level(case: str) -> dict:
    levels = _labels(os.path.join(case, "0", "polyMesh", "cellLevel"))
    alpha = open(os.path.join(case, "0", "alpha.c4"), encoding="utf-8", errors="replace").read()
    boundary = alpha.split("boundaryField", 1)[1]
    body = "\n".join(str(level) for level in levels)
    text = f"""/*--------------------------------*- C++ -*----------------------------------*\\
  =========                 |
  \\\\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\\\    /   O peration     | Website:  https://openfoam.org
    \\\\  /    A nd           | Version:  9
     \\\\/     M anipulation  |
\\*---------------------------------------------------------------------------*/
FoamFile
{{
    format      ascii;
    class       volScalarField;
    location    "0";
    object      cellLevel;
}}
// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //

dimensions      [0 0 0 0 0 0 0];

internalField   nonuniform List<scalar>
{len(levels)}
(
{body}
)
;

boundaryField{boundary}"""
    dest = os.path.join(case, "0", "cellLevel")
    with open(dest, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    counts = {}
    for level in levels:
        counts[str(level)] = counts.get(str(level), 0) + 1
    return {"cells": len(levels), "levels": counts}


def main() -> int:
    os.makedirs(ROOT, exist_ok=True)
    base = replace(CaseInputs2D(), charge_shape="Hemisphere", mass_kg=1.0, rho_charge=1630.0)
    charge = physical_charge_geometry(base)
    diameter = 2.0 * charge.radius_m
    cell = diameter / 10.0
    extent = 2.0 * diameter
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
        end_time_s=1.0e-4,
    )
    case = Generator2D(ROOT).generate(NAME, inputs)
    phase = open(os.path.join(case, "constant", "phaseProperties"), encoding="utf-8").read()
    radius = re.search(r"\bradius\s+([0-9.eE+-]+)\s*;", phase)
    points = re.search(r"points\s+\(\(([^)]+)\)\)", phase)
    dynamic = open(os.path.join(case, "constant", "dynamicMeshDict"), encoding="utf-8").read()
    fields = open(os.path.join(case, "system", "setFieldsDict"), encoding="utf-8").read()
    report = {
        "case": case,
        "radius_m": charge.radius_m,
        "domain_m": extent,
        "cell_m": cell,
        "base_divisions": extent / cell,
        "startup_buffer": inputs.buffer_layers,
        "runtime_buffer": inputs.n_buffer_layers_dynamic,
        "activation_radius_m": float(radius.group(1)) if radius else None,
        "initiation_point": points.group(1).split() if points else None,
        "partial_cell": inputs.partial_cell_initialization,
        "has_hemisphericalMassToCell": "hemisphericalMassToCell" in fields,
        "startup_level": "level 4;" in fields,
        "runtime_level": "maxRefinement 4;" in dynamic,
        "runtime_buffer_in_dict": "nBufferLayers 2;" in dynamic,
    }
    if "--generate-only" in sys.argv:
        print(json.dumps(report, indent=2))
        return 0
    command = Generator2D(ROOT).initialization_command(inputs)
    result = run_wsl_command(case, command, timeout_s=600)
    report["init_ok"] = result.ok
    report["init_exit"] = result.exit_code
    if not result.ok:
        report["tail"] = ((result.stdout or "") + (result.stderr or ""))[-2000:]
        print(json.dumps(report, indent=2))
        return 1
    report["mesh"] = _write_cell_level(case)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
