"""Fixed-mesh partial-cell mass for a hemisphere, sphere, and cylinder."""
import json
import os
import sys
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from models_2d import CaseInputs2D
from partial_cell_2d import analytic_charge
from physical_charge_geometry import physical_charge_geometry

base = replace(CaseInputs2D(), mass_kg=1.0, rho_charge=1630.0, partial_cell_initialization=True, mesh_mode="Fixed Mesh")
hemi = physical_charge_geometry(replace(base, charge_shape="Hemisphere"))
cell = 2.0 * hemi.radius_m / 20.0
extent = 4.0 * hemi.radius_m
rows = {}
for shape, hob in (("Hemisphere", 0.0), ("Sphere", hemi.radius_m), ("Cylinder", 0.2)):
    inputs = replace(
        base,
        charge_shape=shape,
        height_of_burst=hob,
        radius=extent if shape != "Cylinder" else 0.4,
        height=extent if shape != "Cylinder" else 0.5,
        cell_size=cell if shape != "Cylinder" else 0.01,
        charge_aspect=1.0,
    )
    rows[shape] = analytic_charge(inputs)
print(json.dumps(rows, indent=2))
