"""Geometric partial-cell fill for a fixed axisymmetric wedge.

The fraction is the overlap of the prescribed charge with each straight-edged
wedge cell. Charge density and specific energy are not rescaled. AMR is outside
this module.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from typing import Any, Dict, List, Tuple

import numpy as np

from axisymmetric_2d import align_axisymmetric_domain
from generator_2d import WEDGE_HALF_ANGLE_DEG
from ig_source_state import direct_axisymmetric_burst
from models import is_ideal_gas_source
from physical_charge_geometry import physical_charge_geometry
from remap_snapshot_1d import _parse_internal_field

HALF = float(np.radians(WEDGE_HALF_ANGLE_DEG))
FACTOR = float(np.sin(HALF) * np.cos(HALF) * np.pi / HALF)
REVOLUTION = 360.0 / (2.0 * WEDGE_HALF_ANGLE_DEG)


def partial_cell_supported(inputs: Any) -> bool:
    return (
        str(getattr(inputs, "initialization_source", "")) == "Direct Charge"
        and str(getattr(inputs, "mesh_mode", "")) == "Fixed Mesh"
        and bool(getattr(inputs, "partial_cell_initialization", False))
    )


def analytic_charge(inputs: Any) -> Dict[str, float]:
    """Represented mass from the wedge geometry, before a mesh file exists."""
    domain = align_axisymmetric_domain(inputs.radius, inputs.height, inputs.cell_size)
    charge = physical_charge_geometry(inputs)
    shape = charge.shape
    radius = charge.radius_m if shape in ("Sphere", "Hemisphere") else charge.cylinder_radius_m
    table = _cell_table(domain, float(inputs.height_of_burst), shape, radius, charge.length_m)
    rho = float(inputs.rho_charge)
    represented = rho * sum(row[2] * row[3] for row in table)
    requested = float(inputs.mass_kg)
    full = sum(1 for row in table if row[3] > 1.0 - 1.0e-8)
    partial = sum(1 for row in table if 1.0e-12 < row[3] <= 1.0 - 1.0e-8)
    return {
        "requested_mass_kg": requested,
        "represented_mass_kg": represented,
        "mass_discrepancy": represented / requested - 1.0,
        "charge_density_kg_m3": rho,
        "full_cells": float(full),
        "partial_cells": float(partial),
    }


def apply_partial_cell_fields(case_dir: str, inputs: Any) -> Dict[str, float]:
    """Replace whole-cell charge fields with geometric fractions. Mesh must exist."""
    domain = align_axisymmetric_domain(inputs.radius, inputs.height, inputs.cell_size)
    charge = physical_charge_geometry(inputs)
    shape = charge.shape
    radius = charge.radius_m if shape in ("Sphere", "Hemisphere") else charge.cylinder_radius_m
    table = _cell_table(domain, float(inputs.height_of_burst), shape, radius, charge.length_m)
    zero = os.path.join(case_dir, "0")
    if not os.path.isdir(zero):
        shutil.copytree(os.path.join(case_dir, "0.orig"), zero)
    order = _order(case_dir, table)
    fraction = np.array([table[n][3] for n in order], dtype=float)
    volume = _values(os.path.join(zero, "V"))
    full = volume * REVOLUTION
    rho = float(inputs.rho_charge)
    if is_ideal_gas_source(getattr(inputs, "source_model", None)):
        burst = direct_axisymmetric_burst(
            mass_kg=float(inputs.mass_kg),
            rho_charge=rho,
            energy_j_per_kg=float(inputs.energy_j_per_kg),
            p_atm=float(inputs.p_atm),
            t_atm=float(inputs.t_atm),
        )
        mixed_rho = fraction * burst.rho_source + (1.0 - fraction) * burst.rho_ambient
        energy = (
            fraction * burst.rho_source * burst.e_source
            + (1.0 - fraction) * burst.rho_ambient * burst.e_ambient
        )
        specific = energy / mixed_rho
        _write_scalar(os.path.join(zero, "rho"), mixed_rho)
        _write_scalar(os.path.join(zero, "p"), (burst.gamma - 1.0) * mixed_rho * specific)
        _write_scalar(os.path.join(zero, "T"), specific / burst.cv)
    else:
        _write_scalar(os.path.join(zero, "alpha.c4"), fraction)
    represented = float(np.sum(fraction * rho * full))
    stats = {
        "requested_mass_kg": float(inputs.mass_kg),
        "represented_mass_kg": represented,
        "mass_discrepancy": represented / float(inputs.mass_kg) - 1.0,
        "charge_density_kg_m3": rho,
        "full_cells": float(np.count_nonzero(fraction > 1.0 - 1.0e-8)),
        "partial_cells": float(np.count_nonzero((fraction > 1.0e-12) & (fraction <= 1.0 - 1.0e-8))),
        "fraction_min": float(np.min(fraction)),
        "fraction_max": float(np.max(fraction)),
    }
    _record(case_dir, stats)
    return stats


def _cell_table(domain, centre_z, shape, radius, length) -> List[Tuple[float, float, float, float]]:
    dx = float(domain.cell_size)
    rows = []
    for j in range(int(domain.vertical_cells)):
        z0 = j * dx
        z1 = (j + 1) * dx
        for i in range(int(domain.radial_cells)):
            r0 = i * dx
            r1 = (i + 1) * dx
            volume = (r1 * r1 - r0 * r0) * FACTOR * dx
            radial = (2.0 * np.cos(HALF) / 3.0) * ((r1**3 - r0**3) / (r1**2 - r0**2))
            overlap = _overlap(r0, r1, z0, z1, centre_z, shape, radius, length)
            frac = 0.0 if volume <= 0.0 else min(1.0, max(0.0, overlap / volume))
            rows.append((float(radial), float(0.5 * (z0 + z1)), float(volume), float(frac)))
    return rows


def _overlap(r0, r1, z0, z1, centre_z, shape, radius, length) -> float:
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


def _values(path: str) -> np.ndarray:
    array, uniform = _parse_internal_field(path, is_vector=False)
    if array is not None:
        return np.asarray(array, dtype=float)
    if uniform is None:
        raise RuntimeError(path)
    return np.asarray([float(uniform)], dtype=float)


def _order(case_dir: str, table) -> List[int]:
    array, _uniform = _parse_internal_field(os.path.join(case_dir, "0", "C"), is_vector=True)
    if array is None:
        raise RuntimeError("writeCellCentres did not produce 0/C")
    centres = np.asarray(array, dtype=float)
    index = []
    for point in centres:
        best = None
        best_d = 1.0e9
        for n, row in enumerate(table):
            dist = abs(row[0] - float(point[0])) + abs(row[1] - float(point[1]))
            if dist < best_d:
                best = n
                best_d = dist
        if best_d > 1.0e-6:
            raise RuntimeError(f"unmatched cell centre {point}")
        index.append(int(best))
    if len(set(index)) != len(table):
        raise RuntimeError("cell-centre map is not one to one")
    return index


def _write_scalar(path: str, values: np.ndarray) -> None:
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    body = "\n".join(f"{float(value):.12g}" for value in values)
    block = f"internalField nonuniform List<scalar>\n{len(values)}\n(\n{body}\n)"
    updated, count = re.subn(r"internalField\s+uniform\s+[^;]+", block, text, count=1)
    if count != 1:
        raise RuntimeError(path)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(updated)


def _record(case_dir: str, stats: Dict[str, float]) -> None:
    path = os.path.join(case_dir, "case_2d.json")
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    data["charge_initialization"] = {
        "method": "partial-cell",
        **stats,
        "note": (
            "Boundary cells use the geometric overlap. Charge density is the "
            "user value. Mass is not rescaled."
        ),
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
