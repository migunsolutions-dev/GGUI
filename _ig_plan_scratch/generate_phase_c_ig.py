"""Generate the Phase C BF-IG sanity case. Does not run OpenFOAM."""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from generator_1d import Generator1D
from ig_source_state import audit_dict, derive_ig_state
from models import SOURCE_MODEL_IG, CaseInputs1D
from profiles import compute_recommended_1d, get_profile

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_c_ig")


def main() -> str:
    mass = 1.0
    rho = 1630.0
    energy = 4.29e6
    p_atm = 101325.0
    t_atm = 288.0
    cell_size = 0.001
    radius = 0.2
    charge_radius = (3.0 * mass / (4.0 * 3.141592653589793 * rho)) ** (1.0 / 3.0)
    rec = compute_recommended_1d(
        radius=radius,
        cell_size=cell_size,
        charge_radius=charge_radius,
        profile=get_profile("Balanced"),
        max_cfl_from_ui=0.4,
    )
    inputs = CaseInputs1D(
        radius=radius,
        cell_size=cell_size,
        p_atm=p_atm,
        t_atm=t_atm,
        mass_kg=mass,
        rho_charge=rho,
        energy_j_per_kg=energy,
        material_props={"rho": rho, "A": 1.0, "B": 1.0, "R1": 1.0, "R2": 1.0, "omega": 0.3, "E0": energy},
        max_cfl=0.4,
        end_time_s=5.0e-5,
        material_name="TNT",
        source_model=SOURCE_MODEL_IG,
        n_probes=40,
        probe_write_interval_steps=10,
    )
    if os.path.isdir(OUT):
        import shutil

        shutil.rmtree(OUT)
    os.makedirs(OUT, exist_ok=True)
    case_dir = Generator1D(OUT).generate("tnt_1kg_ig", inputs, rec)
    state = derive_ig_state(
        mass_kg=mass,
        rho_charge=rho,
        energy_j_per_kg=energy,
        p_atm=p_atm,
        t_atm=t_atm,
        r_min_m=rec.r_min,
        cell_size_m=cell_size,
    )
    expected = {
        "case_dir": case_dir,
        "r_min_m": rec.r_min,
        "dt0": rec.dt0,
        "maxCo": rec.maxCo,
        "audit": audit_dict(state, case_path=case_dir, material_name="TNT"),
    }
    with open(os.path.join(OUT, "phase_c_expected.json"), "w", encoding="utf-8") as handle:
        json.dump(expected, handle, indent=2)
    print(case_dir)
    print(json.dumps({
        "r_min_m": rec.r_min,
        "n_source_cells": state.shell.n_cells,
        "set_fields_radius_m": state.shell.set_fields_radius_m,
        "rho_source": state.rho_source,
        "p_source": state.p_source,
        "T_source": state.t_source,
        "E_initial_sensible_J": state.e_initial_sensible_j,
        "E_detonation_added_J": state.e_detonation_added_j,
        "E_final_internal_J": state.e_final_internal_j,
        "DeltaE_J": state.delta_e_j,
        "DeltaE_error_rel": state.detonation_energy_error_rel,
    }, indent=2))
    return case_dir


if __name__ == "__main__":
    main()
