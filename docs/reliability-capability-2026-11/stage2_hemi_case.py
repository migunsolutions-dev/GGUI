"""Write the first Stage 2 hemisphere reconstruction case. Does not run the solver."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import replace

from generator_2d import Generator2D
from models_2d import CaseInputs2D
from physical_charge_geometry import physical_charge_geometry

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"


def main() -> None:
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
        cores=1,
        end_time_s=1.0e-4,
    )
    case = Generator2D(ROOT).generate("hemi_ref_L4", inputs)
    print(json.dumps({
        "case": case,
        "radius_m": charge.radius_m,
        "diameter_m": diameter,
        "hemisphere_volume_m3": charge.volume_m3,
        "domain_m": extent,
        "cell_m": cell,
        "base_divisions": extent / cell,
        "startup_level": 4,
        "runtime_max_level": 4,
        "startup_buffer_layers": inputs.buffer_layers,
        "detonation_height_m": inputs.detonation_height,
        "initiation_point": [0.0, inputs.detonation_height, 0.0],
    }, indent=2))


if __name__ == "__main__":
    main()
