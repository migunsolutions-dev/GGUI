"""Generate 1D/2D/3D JWL dictionaries and extract the written initiation E0.

Does not change the JWL production path. Output is for the hard-gate report.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from dataclasses import replace

from generator_1d import Generator1D
from generator_2d import Generator2D
from generator_3d import Generator3D
from jwl_source_energy import audit_jwl_energy, budget_dict
from models import CaseInputs3D
from models_2d import CaseInputs2D
from test_generator_1d import _inputs, _rec


E0_RE = re.compile(r"\bE0\s+([-+0-9.eE]+)")


def _extract_e0(phase_text: str) -> float:
    match = E0_RE.search(phase_text)
    if match is None:
        raise RuntimeError("No E0 token in phaseProperties")
    return float(match.group(1))


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def generate_1d(root: str) -> dict:
    inputs = replace(
        _inputs("Terminate"),
        material_name="TNT",
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
    )
    case = Generator1D(root).generate("jwl_1d", inputs, _rec())
    text = _read(os.path.join(case, "constant", "phaseProperties"))
    return {
        "dimension": "1D",
        "case_dir": case,
        "written_E0": _extract_e0(text),
        "gui_energy_j_per_kg": inputs.energy_j_per_kg,
        "material_name": inputs.material_name,
        "rho_charge": inputs.rho_charge,
        "has_phases_c4_air": "phases (c4 air)" in text,
        "initiation_excerpt": _initiation_excerpt(text),
    }


def generate_2d(root: str) -> dict:
    inputs = CaseInputs2D(
        radius=1.5,
        height=1.5,
        cell_size=0.01,
        mass_kg=1.0,
        material_name="TNT",
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        mesh_mode="Fixed Mesh",
    )
    case = Generator2D(root).generate("jwl_2d", inputs)
    text = _read(os.path.join(case, "constant", "phaseProperties"))
    return {
        "dimension": "2D",
        "case_dir": case,
        "written_E0": _extract_e0(text),
        "gui_energy_j_per_kg": inputs.energy_j_per_kg,
        "material_name": inputs.material_name,
        "rho_charge": inputs.rho_charge,
        "has_phases_c4_air": "phases (c4 air)" in text,
        "initiation_excerpt": _initiation_excerpt(text),
    }


def generate_3d(root: str) -> dict:
    inputs = CaseInputs3D(
        min_point=(-2.0, -2.0, 0.0),
        max_point=(2.0, 2.0, 4.0),
        cell_size=0.5,
        charge_center=(0.0, 0.0, 2.0),
        charge_shape="Sphere",
        mass_kg=25.0,
        cylinder_radius=0.1,
        cylinder_axis="Z",
        material_name="TNT",
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        p_atm=101325.0,
        t_atm=288.0,
        end_time_s=1e-3,
        delta_t=1e-7,
        write_interval_steps=10,
        cores=1,
        enable_dyn_refine=True,
        enable_local_refinement=True,
        refine_min=2,
        refine_max=3,
        dyn_refine_max=1,
        charge_refinement_level=2,
        charge_outer_refine_enable=True,
        charge_outer_refine_min=2,
        charge_outer_refine_max=3,
        charge_capture_mode="auto",
        charge_capture_factor=1.0,
    )
    case = Generator3D(root).generate("jwl_3d", inputs)
    text = _read(os.path.join(case, "constant", "phaseProperties"))
    return {
        "dimension": "3D",
        "case_dir": case,
        "written_E0": _extract_e0(text),
        "gui_energy_j_per_kg": inputs.energy_j_per_kg,
        "material_name": inputs.material_name,
        "rho_charge": inputs.rho_charge,
        "has_phases_c4_air": "phases (c4 air)" in text,
        "initiation_excerpt": _initiation_excerpt(text),
    }


def _initiation_excerpt(text: str) -> str:
    start = text.find("initiation")
    if start < 0:
        return ""
    return text[start:start + 220]


def main() -> None:
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jwl_e0_audit")
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ggui_jwl_e0_") as td:
        generated = {
            "1D": generate_1d(os.path.join(td, "1d")),
            "2D": generate_2d(os.path.join(td, "2d")),
            "3D": generate_3d(os.path.join(td, "3d")),
        }
    budgets = {}
    for dim, info in generated.items():
        budget = audit_jwl_energy(
            dimension=dim,
            mass_kg=1.0 if dim != "3D" else 25.0,
            rho_charge=info["rho_charge"],
            energy_j_per_kg=info["gui_energy_j_per_kg"],
            material_name=info["material_name"],
            written_initiation_E0=info["written_E0"],
        )
        budgets[dim] = budget_dict(budget)
        info["blastfoam_e0_J_kg"] = budget.blastfoam_e0_j_per_kg
        info["chemical_added_over_W_E_charge"] = budget.represented_chemical_over_intended
        info["E0_if_gui_energy_were_specific_Pa"] = budget.volumetric_E0_if_gui_energy_were_specific
    payload = {"generated_dictionaries": generated, "budgets": budgets}
    dest = os.path.join(out_dir, "generated_jwl_e0.json")
    with open(dest, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    print(dest)
    for dim, info in generated.items():
        print(
            f"{dim}: written E0={info['written_E0']:g}  "
            f"e0=E0/rho0={info['blastfoam_e0_J_kg']:g} J/kg  "
            f"added/intended={info['chemical_added_over_W_E_charge']:.6g}"
        )


if __name__ == "__main__":
    main()
