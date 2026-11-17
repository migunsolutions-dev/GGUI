"""Print the IG working-candidate audit and the BF-JWL energy budget."""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import ig_source_state as igs
import jwl_source_energy as jse


def main() -> None:
    st = igs.derive_ig_state(
        mass_kg=1.0,
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        p_atm=101325.0,
        t_atm=288.0,
        r_min_m=0.01,
        cell_size_m=0.001,
    )
    ig = igs.audit_dict(st, material_name="TNT")
    jwl_1d = jse.budget_dict(
        jse.audit_jwl_energy(
            dimension="1D",
            mass_kg=1.0,
            rho_charge=1630.0,
            energy_j_per_kg=4.29e6,
            material_name="TNT",
        )
    )
    jwl_2d = jse.budget_dict(
        jse.audit_jwl_energy(
            dimension="2D",
            mass_kg=1.0,
            rho_charge=1630.0,
            energy_j_per_kg=4.29e6,
            material_name="TNT",
        )
    )
    print("=== IG working-candidate audit (TNT 1 kg, dx=1 mm) ===")
    print(json.dumps(ig, indent=2))
    print()
    print("=== BF-JWL 1D energy budget ===")
    print(jse.print_budget(jse.audit_jwl_energy(
        dimension="1D", mass_kg=1.0, rho_charge=1630.0, energy_j_per_kg=4.29e6
    )))
    print()
    print("=== BF-JWL 2D energy budget ===")
    print(jse.print_budget(jse.audit_jwl_energy(
        dimension="2D", mass_kg=1.0, rho_charge=1630.0, energy_j_per_kg=4.29e6
    )))
    print()
    print("IG production_energy_convention:", ig["energy_convention"]["production"])
    print("same W/rho/E_charge energy-equivalent to JWL:",
          jwl_1d["equivalence_to_ig"]["same_W_rho_E_charge_is_energy_equivalent"])
    print("1D represented chemical / intended:",
          f"{jwl_1d['chemical_release']['represented_chemical_over_intended']:.6g}")
    print("2D represented chemical / intended:",
          f"{jwl_2d['chemical_release']['represented_chemical_over_intended']:.6g}")


if __name__ == "__main__":
    main()
