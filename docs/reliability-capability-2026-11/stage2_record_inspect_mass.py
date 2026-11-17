"""Record the initialized inspection-case mass. Does not run blastFoam."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import replace

from axisymmetric_2d import align_axisymmetric_domain, direct_selected_volume_m3
from charge_mass_2d import record_measured_charge, REVOLUTION_FACTOR
from models_2d import CaseInputs2D
from physical_charge_geometry import physical_charge_geometry

CASE = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2\hemi_ref_L4_inspect"


def scalars(name):
    text = open(os.path.join(CASE, "0", name), encoding="utf-8", errors="replace").read()
    start = re.search(r"internalField\s+nonuniform\s+List<\w+>\s+(\d+)", text)
    if not start:
        uniform = re.search(r"internalField\s+uniform\s+([^;]+);", text)
        return float(uniform.group(1).split()[0])
    values = []
    for line in text[start.end():].splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(float(stripped))
    return values


def main() -> None:
    alpha = scalars("alpha.c4")
    rho = scalars("rho.c4")
    volume = scalars("V")
    if isinstance(rho, float):
        rho = [rho] * len(alpha)
    sector_mass = sum(a * r * v for a, r, v in zip(alpha, rho, volume))
    represented = sector_mass * REVOLUTION_FACTOR
    base_inputs = replace(
        CaseInputs2D(),
        charge_shape="Hemisphere",
        mass_kg=1.0,
        rho_charge=1630.0,
        height_of_burst=0.0,
        radius=0.2656508757674239,
        height=0.2656508757674239,
        cell_size=0.013282543788371196,
    )
    domain = align_axisymmetric_domain(base_inputs.radius, base_inputs.height, base_inputs.cell_size)
    geom = physical_charge_geometry(base_inputs)
    base_cells, base_volume = direct_selected_volume_m3(
        domain, 0.0, "Hemisphere", geom.radius_m
    )
    base_mass = 1630.0 * base_volume
    active = [r for a, r in zip(alpha, rho) if a > 1e-12]
    stats = {
        "basis": "measured-after-initialization",
        "prescribed_density_kg_m3": 1630.0,
        "field_density_min_kg_m3": min(active),
        "field_density_max_kg_m3": max(active),
        "density_matches_prescribed": abs(min(active) - 1630.0) <= 1e-6 and abs(max(active) - 1630.0) <= 1e-6,
        "requested_mass_kg": 1.0,
        "euclidean_volume_m3": 1.0 / 1630.0,
        "euclidean_mass_kg": 1.0,
        "sector_volume_m3": sum(a * v for a, v in zip(alpha, volume)),
        "sector_mass_kg": sector_mass,
        "revolution_factor": REVOLUTION_FACTOR,
        "represented_mass_kg": represented,
        "mass_discrepancy": represented - 1.0,
        "base_mesh_represented_mass_kg": base_mass,
        "base_mesh_discrepancy": base_mass - 1.0,
        "base_mesh_cells": base_cells,
        "initialized_cells": sum(1 for a in alpha if a > 1e-12),
        "cell_size_m": 0.013282543788371196,
        "height_of_burst_m": 0.0,
    }
    record_measured_charge(CASE, stats)
    print(json.dumps({
        "represented_mass_kg": represented,
        "sector_mass_kg": sector_mass,
        "density_min": min(active),
        "density_max": max(active),
        "charge_cells": stats["initialized_cells"],
    }, indent=2))


if __name__ == "__main__":
    main()
