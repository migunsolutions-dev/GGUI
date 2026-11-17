"""E-01: initialization-only charge mass. Does not run blastFoam.

Writes cases under %TEMP%/ggui_e01_charge and prints a JSON summary.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from axisymmetric_2d import DYNAMIC_MESH, FIXED_MESH
from charge_seed_plan import SEED_MODE_MANUAL, SEED_MODE_OFF
from generator_2d import Generator2D, WEDGE_HALF_ANGLE_DEG
from ig_source_state import direct_axisymmetric_burst
from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL
from models_2d import CaseInputs2D
from remap_snapshot_1d import _parse_internal_field
from wsl_runtime import run_wsl_command

REVOLUTION = 360.0 / (2.0 * WEDGE_HALF_ANGLE_DEG)
ROOT = os.path.join(os.environ.get("TEMP", "."), "ggui_e01_charge")


def _values(path: str) -> np.ndarray:
    array, uniform = _parse_internal_field(path, is_vector=False)
    if array is not None:
        return np.asarray(array, dtype=float)
    if uniform is None:
        raise RuntimeError(f"unreadable field {path}")
    return np.asarray([float(uniform)], dtype=float)


def _broadcast(values: np.ndarray, n: int) -> np.ndarray:
    if values.size == 1:
        return np.full(n, float(values[0]))
    if values.size != n:
        raise RuntimeError(f"field length {values.size} != {n}")
    return values


def measure(case: str, kind: str) -> dict:
    time0 = os.path.join(case, "0")
    volume = _values(os.path.join(time0, "V"))
    n = int(volume.size)
    full = volume * REVOLUTION
    if kind == "ig":
        rho = _broadcast(_values(os.path.join(time0, "rho")), n)
        pressure = _broadcast(_values(os.path.join(time0, "p")), n)
        ambient = float(np.min(rho))
        source = float(np.max(rho))
        mask = rho > 0.5 * (ambient + source)
        mass = float(np.sum(rho[mask] * full[mask]))
        gamma = 1.4
        e = pressure / ((gamma - 1.0) * rho)
        e_ambient = float(np.min(e))
        added = float(np.sum((e[mask] - e_ambient) * rho[mask] * full[mask]))
        selected = int(np.count_nonzero(mask))
    else:
        alpha = _broadcast(_values(os.path.join(time0, "alpha.c4")), n)
        rho_charge = 1630.0
        mass = float(np.sum(alpha * full) * rho_charge)
        added = None
        selected = int(np.count_nonzero(alpha > 1.0e-8))
        source = rho_charge
    return {
        "cells": n,
        "selected_cells": selected,
        "mass_kg": mass,
        "added_energy_j": added,
        "source_rho": source,
        "revolution_factor": REVOLUTION,
    }


def main() -> int:
    os.makedirs(ROOT, exist_ok=True)
    burst = direct_axisymmetric_burst(
        mass_kg=1.0,
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        p_atm=101325.0,
        t_atm=288.15,
    )
    specs = [
        ("ig_dx15mm", SOURCE_MODEL_IG, FIXED_MESH, 0.015, SEED_MODE_OFF, 0),
        ("ig_dx10mm", SOURCE_MODEL_IG, FIXED_MESH, 0.010, SEED_MODE_OFF, 0),
        ("jwl_fixed_dx15mm", SOURCE_MODEL_JWL, FIXED_MESH, 0.015, SEED_MODE_OFF, 0),
        ("jwl_seed2_dx15mm", SOURCE_MODEL_JWL, DYNAMIC_MESH, 0.015, SEED_MODE_MANUAL, 2),
    ]
    gen = Generator2D(ROOT)
    rows = []
    for name, model, mesh, dx, seed_mode, level in specs:
        inputs = replace(
            CaseInputs2D(),
            source_model=model,
            initialization_source="Direct Charge",
            mesh_mode=mesh,
            cell_size=dx,
            radius=0.30,
            height=0.40,
            height_of_burst=0.20,
            mass_kg=1.0,
            rho_charge=1630.0,
            energy_j_per_kg=4.29e6,
            charge_seed_mode=seed_mode,
            charge_refinement_level=level,
            cores=1,
            end_time_s=1.0e-6,
        )
        case = gen.generate(name, inputs)
        command = gen.initialization_command(inputs) + " && postProcess -func writeCellVolumes"
        result = run_wsl_command(case, command, timeout_s=300)
        row = {
            "name": name,
            "model": model,
            "mesh": mesh,
            "dx_m": dx,
            "seed_mode": seed_mode,
            "seed_level": level,
            "case": case,
            "exit_code": result.exit_code,
            "ok": result.ok,
            "geometric_radius_m": burst.radius_m,
            "requested_mass_kg": 1.0,
            "requested_added_energy_j": 4.29e6,
        }
        if result.ok:
            row.update(measure(case, "ig" if model == SOURCE_MODEL_IG else "jwl"))
            if row["mass_kg"]:
                row["mass_error"] = row["mass_kg"] / 1.0 - 1.0
        else:
            tail = (result.stderr or result.stdout or "")[-1500:]
            row["error_tail"] = tail
        rows.append(row)
        print(json.dumps({k: v for k, v in row.items() if k != "error_tail"}, default=str))
        if not result.ok:
            print(row.get("error_tail", ""))
    out = os.path.join(ROOT, "e01_summary.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=2, default=str)
    print("wrote", out)
    return 0 if all(row.get("ok") for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
