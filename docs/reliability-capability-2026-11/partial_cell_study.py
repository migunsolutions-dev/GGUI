"""Fixed-mesh partial-cell prototype. Does not change production initialization.

Whole-cell cases use the current generator and setFields. Partial-cell cases
start from the same mesh and replace only the charge indicator:

- Ideal-Gas: each cell is a volume mixture of charge gas and air. The charge
  portion keeps the user density and specific energy.
- JWL: alpha.c4 is the geometric volume fraction. rho.c4 stays the user density.

The fraction is the overlap of the prescribed charge with the straight-edged
wedge cell, using the same revolution volume that matched OpenFOAM cell volumes.
AMR is not included.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time

import numpy as np
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from axisymmetric_2d import FIXED_MESH, align_axisymmetric_domain
from charge_seed_plan import SEED_MODE_OFF
from generator_2d import Generator2D, WEDGE_HALF_ANGLE_DEG
from ig_source_state import direct_axisymmetric_burst
from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL
from models_2d import CaseInputs2D, ProbePoint2D
from physical_charge_geometry import physical_charge_geometry
from remap_snapshot_1d import _parse_internal_field
from wsl_runtime import run_wsl_command

ROOT = os.path.join(os.environ.get("TEMP", "."), "ggui_partial_cell")
HALF = np.radians(WEDGE_HALF_ANGLE_DEG)
FACTOR = np.sin(HALF) * np.cos(HALF) * np.pi / HALF
REVOLUTION = 360.0 / (2.0 * WEDGE_HALF_ANGLE_DEG)
END = 8.0e-5


def _cell_table(domain, centre_z, shape, radius, length):
    dx = float(domain.cell_size)
    nr = int(domain.radial_cells)
    nz = int(domain.vertical_cells)
    rows = []
    for j in range(nz):
        z0 = j * dx
        z1 = (j + 1) * dx
        for i in range(nr):
            r0 = i * dx
            r1 = (i + 1) * dx
            volume = (r1 * r1 - r0 * r0) * FACTOR * dx
            radial = (2.0 * np.cos(HALF) / 3.0) * ((r1**3 - r0**3) / (r1**2 - r0**2))
            overlap = _overlap(r0, r1, z0, z1, centre_z, shape, radius, length)
            frac = 0.0 if volume <= 0.0 else min(1.0, max(0.0, overlap / volume))
            rows.append((radial, 0.5 * (z0 + z1), volume, frac))
    return rows


def _overlap(r0, r1, z0, z1, centre_z, shape, radius, length):
    if shape == "Cylinder":
        z_lo = max(z0, centre_z - 0.5 * length)
        z_hi = min(z1, centre_z + 0.5 * length)
        if z_hi <= z_lo or r0 >= radius:
            return 0.0
        r_hi = min(r1, radius)
        return (r_hi * r_hi - r0 * r0) * FACTOR * (z_hi - z_lo)
    samples = 80
    dz = (z1 - z0) / samples
    total = 0.0
    radius2 = radius * radius
    for sample in range(samples):
        z = z0 + (sample + 0.5) * dz
        remain = radius2 - (z - centre_z) ** 2
        if remain <= 0.0:
            continue
        r_hi = min(r1, remain**0.5)
        if r_hi <= r0:
            continue
        total += (r_hi * r_hi - r0 * r0) * FACTOR * dz
    return total


def _values(path, vector=False):
    array, uniform = _parse_internal_field(path, is_vector=vector)
    if array is not None:
        return np.asarray(array, dtype=float)
    if uniform is None:
        raise RuntimeError(path)
    return np.asarray([float(uniform)] if not vector else uniform, dtype=float)


def _order(case, table):
    centres = _values(os.path.join(case, "0", "C"), vector=True)
    if centres.ndim != 2:
        raise RuntimeError("cell centres were not written")
    index = []
    for point in centres:
        radial = float(point[0])
        height = float(point[1])
        best = None
        best_d = 1.0e9
        for n, row in enumerate(table):
            dist = abs(row[0] - radial) + abs(row[1] - height)
            if dist < best_d:
                best = n
                best_d = dist
        if best_d > 1.0e-6:
            raise RuntimeError(f"unmatched cell centre {point} distance {best_d}")
        index.append(best)
    if len(set(index)) != len(table):
        raise RuntimeError("cell-centre map is not one to one")
    return index


def _write_scalar(path, values):
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    body = "\n".join(f"{float(value):.12g}" for value in values)
    block = (
        f"internalField nonuniform List<scalar>\n{len(values)}\n(\n{body}\n)"
    )
    updated, count = re.subn(
        r"internalField\s+uniform\s+[^;]+",
        block,
        text,
        count=1,
    )
    if count != 1:
        raise RuntimeError(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(updated)


def _prepare_partial(case, inputs, burst):
    started = time.perf_counter()
    domain = align_axisymmetric_domain(inputs.radius, inputs.height, inputs.cell_size)
    charge = physical_charge_geometry(inputs)
    shape = charge.shape
    radius = charge.radius_m if shape == "Sphere" else charge.cylinder_radius_m
    table = _cell_table(domain, inputs.height_of_burst, shape, radius, charge.length_m)
    zero = os.path.join(case, "0")
    if os.path.isdir(zero):
        shutil.rmtree(zero)
    shutil.copytree(os.path.join(case, "0.orig"), zero)
    init = run_wsl_command(
        case,
        "blockMesh && postProcess -func writeCellCentres && postProcess -func writeCellVolumes",
        timeout_s=180,
    )
    if not init.ok:
        return {"ok": False, "tail": (init.stderr or init.stdout or "")[-800:]}, None
    order = _order(case, table)
    fraction = np.array([table[n][3] for n in order], dtype=float)
    volume = _values(os.path.join(case, "0", "V"))
    full = volume * REVOLUTION
    if inputs.source_model == SOURCE_MODEL_IG:
        rho_c = float(burst.rho_source)
        rho_a = float(burst.rho_ambient)
        e_c = float(burst.e_source)
        e_a = float(burst.e_ambient)
        rho = fraction * rho_c + (1.0 - fraction) * rho_a
        energy = fraction * rho_c * e_c + (1.0 - fraction) * rho_a * e_a
        specific = energy / rho
        pressure = (burst.gamma - 1.0) * rho * specific
        _write_scalar(os.path.join(zero, "rho"), rho)
        _write_scalar(os.path.join(zero, "p"), pressure)
        _write_scalar(os.path.join(zero, "T"), specific / burst.cv)
    else:
        _write_scalar(os.path.join(zero, "alpha.c4"), fraction)
        rho_c = float(inputs.rho_charge)
    elapsed = time.perf_counter() - started
    return {
        "ok": True,
        "seconds": elapsed,
        "fraction": fraction,
        "full_volume": full,
        "rho_charge": rho_c,
    }, table


def _measure(case, kind, fraction, full, rho_charge, e_specific):
    folder = os.path.join(case, "0")
    if kind == "ig":
        rho = _values(os.path.join(folder, "rho"))
        pressure = _values(os.path.join(folder, "p"))
        if rho.size == 1:
            rho = np.full(full.shape, float(rho[0]))
            pressure = np.full(full.shape, float(pressure[0]))
        ambient = float(np.min(rho))
        gamma = 1.4
        specific = pressure / ((gamma - 1.0) * rho)
        e_ambient = float(np.min(specific))
        represented = float(np.sum(fraction * rho_charge * full))
        added = float(np.sum((specific - e_ambient) * rho * full))
        density = rho
    else:
        alpha = _values(os.path.join(folder, "alpha.c4"))
        if alpha.size == 1:
            alpha = np.full(full.shape, float(alpha[0]))
        rho_phase = _values(os.path.join(folder, "rho.c4"))
        phase = float(rho_phase[0] if rho_phase.size == 1 else np.max(rho_phase))
        represented = float(np.sum(alpha * phase * full))
        added = represented * e_specific
        density = None
        fraction = alpha
        rho_charge = phase
    full_cells = int(np.count_nonzero(fraction > 1.0 - 1.0e-8))
    empty = int(np.count_nonzero(fraction <= 1.0e-12))
    partial = int(fraction.size - full_cells - empty)
    return {
        "cells": int(full.size),
        "full_cells": full_cells,
        "partial_cells": partial,
        "empty_cells": empty,
        "fraction_min": float(np.min(fraction)),
        "fraction_max": float(np.max(fraction)),
        "represented_mass_kg": represented,
        "added_energy_j": added,
        "charge_density_kg_m3": float(rho_charge),
        "max_cell_density": None if density is None else float(np.max(density)),
    }


def _solve(case):
    started = time.perf_counter()
    result = run_wsl_command(case, "blastFoam", timeout_s=240)
    log = ""
    path = os.path.join(case, "log.blastFoam")
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as handle:
            log = handle.read()
    fatal = "FOAM FATAL" in log or "Floating point exception" in (result.stderr or "")
    return {
        "exit_code": result.exit_code,
        "ok": bool(result.ok) and not fatal,
        "seconds": time.perf_counter() - started,
        "fatal": fatal,
        "tail": (log or result.stderr or result.stdout or "")[-400:],
    }


def _run_one(name, inputs, mode):
    case = os.path.join(ROOT, name)
    if os.path.isdir(case):
        shutil.rmtree(case)
    gen = Generator2D(ROOT)
    gen.generate(name, inputs)
    burst = None
    if inputs.source_model == SOURCE_MODEL_IG:
        burst = direct_axisymmetric_burst(
            mass_kg=float(inputs.mass_kg),
            rho_charge=float(inputs.rho_charge),
            energy_j_per_kg=float(inputs.energy_j_per_kg),
            p_atm=float(inputs.p_atm),
            t_atm=float(inputs.t_atm),
        )
        e_specific = float(inputs.energy_j_per_kg)
        rho_charge = float(burst.rho_source)
    else:
        e_specific = float(inputs.energy_j_per_kg)
        rho_charge = float(inputs.rho_charge)
    charge = physical_charge_geometry(inputs)
    requested_volume = float(charge.volume_m3)
    row = {
        "name": name,
        "mode": mode,
        "model": inputs.source_model,
        "shape": inputs.charge_shape,
        "dx_m": inputs.cell_size,
        "hob_m": inputs.height_of_burst,
        "requested_mass_kg": float(inputs.mass_kg),
        "requested_volume_m3": requested_volume,
    }
    if mode == "whole":
        started = time.perf_counter()
        init = run_wsl_command(
            case,
            gen.initialization_command(inputs)
            + " && postProcess -func writeCellCentres && postProcess -func writeCellVolumes",
            timeout_s=180,
        )
        row["init_seconds"] = time.perf_counter() - started
        row["init_ok"] = init.ok
        if not init.ok:
            row["tail"] = (init.stderr or init.stdout or "")[-800:]
            return row
        domain = align_axisymmetric_domain(inputs.radius, inputs.height, inputs.cell_size)
        radius = charge.radius_m if charge.shape == "Sphere" else charge.cylinder_radius_m
        table = _cell_table(domain, inputs.height_of_burst, charge.shape, radius, charge.length_m)
        order = _order(case, table)
        fraction = np.array([1.0 if table[n][3] >= 0.5 else 0.0 for n in order])
        # Whole-cell selection is the centre test, not a 0.5 cutoff of the overlap.
        fraction = np.array(
            [
                1.0
                if _centre_inside(table[n], inputs, charge)
                else 0.0
                for n in order
            ]
        )
        full = _values(os.path.join(case, "0", "V")) * REVOLUTION
    else:
        prepared, _table = _prepare_partial(case, inputs, burst)
        row["init_seconds"] = prepared.get("seconds")
        row["init_ok"] = prepared.get("ok", False)
        if not prepared.get("ok"):
            row["tail"] = prepared.get("tail")
            return row
        fraction = prepared["fraction"]
        full = prepared["full_volume"]
    measured = _measure(
        case,
        "ig" if inputs.source_model == SOURCE_MODEL_IG else "jwl",
        fraction,
        full,
        rho_charge,
        e_specific,
    )
    measured["mass_discrepancy"] = measured["represented_mass_kg"] / float(inputs.mass_kg) - 1.0
    measured["volume_discrepancy"] = (
        measured["represented_mass_kg"] / rho_charge / requested_volume - 1.0
    )
    row["initialized"] = measured
    row["solver"] = _solve(case)
    return row


def _centre_inside(row, inputs, charge):
    radial, height = row[0], row[1]
    if charge.shape == "Sphere":
        return (radial * radial + (height - inputs.height_of_burst) ** 2) <= charge.radius_m**2 + 1e-12
    return (
        radial <= charge.cylinder_radius_m + 1e-12
        and abs(height - inputs.height_of_burst) <= 0.5 * charge.length_m + 1e-12
    )


def main():
    os.makedirs(ROOT, exist_ok=True)
    specs = []
    for dx, tag in ((0.015, "dx15"), (0.010, "dx10")):
        for mode in ("whole", "partial"):
            specs.append((f"ig_{tag}_{mode}", _inputs(SOURCE_MODEL_IG, dx, 0.20, "Sphere"), mode))
    for mode in ("whole", "partial"):
        specs.append((f"ig_dx15_shift_{mode}", _inputs(SOURCE_MODEL_IG, 0.015, 0.206, "Sphere"), mode))
        specs.append((f"jwl_dx15_{mode}", _inputs(SOURCE_MODEL_JWL, 0.015, 0.20, "Sphere"), mode))
        specs.append((f"jwl_cyl_dx15_{mode}", _inputs(SOURCE_MODEL_JWL, 0.015, 0.20, "Cylinder"), mode))
    rows = []
    for name, inputs, mode in specs:
        row = _run_one(name, inputs, mode)
        rows.append(row)
        shown = {k: v for k, v in row.items() if k not in ("solver",)}
        if "solver" in row:
            shown["solver"] = {k: v for k, v in row["solver"].items() if k != "tail"}
        print(json.dumps(shown, default=str), flush=True)
    out = os.path.join(ROOT, "partial_cell_summary.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=2, default=str)
    print("wrote", out)
    return 0


def _inputs(model, dx, hob, shape):
    return replace(
        CaseInputs2D(),
        source_model=model,
        initialization_source="Direct Charge",
        mesh_mode=FIXED_MESH,
        charge_shape=shape,
        charge_aspect=1.0,
        cell_size=dx,
        radius=0.30,
        height=0.40,
        height_of_burst=hob,
        detonation_height=hob,
        mass_kg=1.0,
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        charge_seed_mode=SEED_MODE_OFF,
        charge_refinement_level=0,
        cores=1,
        end_time_s=END,
        write_interval_time=4.0e-5,
        probes=(ProbePoint2D("P1", 0.10, hob),),
    )


if __name__ == "__main__":
    raise SystemExit(main())
