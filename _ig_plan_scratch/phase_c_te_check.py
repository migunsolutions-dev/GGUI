"""Reconstruct e and T from the existing Phase C setFields p/rho. No rerun."""

from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import ig_source_state as igs

CASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_c_ig", "tnt_1kg_ig")
ZERO = os.path.join(CASE, "0.setFields")
GAMMA = 1.4
CV = 718.0


def field_values(path: str) -> list[float]:
    text = open(path, encoding="utf-8", errors="replace").read()
    nonuniform = re.search(
        r"internalField\s+nonuniform\s+List<scalar>\s+\d+\s*\((.*?)\)",
        text,
        re.S,
    )
    if nonuniform:
        return [float(tok) for tok in nonuniform.group(1).split()]
    uniform = re.search(r"internalField\s+uniform\s+([-+0-9.eE]+)", text)
    if uniform:
        return [float(uniform.group(1))]
    raise RuntimeError(f"unparsed {path}")


def main() -> None:
    p = field_values(os.path.join(ZERO, "p"))
    rho = field_values(os.path.join(ZERO, "rho"))
    t_file = field_values(os.path.join(ZERO, "T"))
    n = min(len(p), len(rho))
    e = [p[i] / ((GAMMA - 1.0) * rho[i]) for i in range(n)]
    t_from_e = [ei / CV for ei in e]
    p_check = [(GAMMA - 1.0) * rho[i] * e[i] for i in range(n)]
    eos_err = max(abs(p_check[i] / p[i] - 1.0) for i in range(n) if p[i] > 0)

    st = igs.derive_ig_state(
        mass_kg=1.0,
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        p_atm=101325.0,
        t_atm=288.0,
        r_min_m=0.01,
        cell_size_m=0.001,
    )
    e_max = max(e)
    t_max = max(t_from_e)
    src = [i for i, pi in enumerate(p) if pi > 10.0 * 101325.0]
    payload = {
        "n_cells": n,
        "n_source_cells": len(src),
        "T_on_disk_after_setFields": t_file[0] if len(t_file) == 1 else max(t_file),
        "T_on_disk_note": (
            "setFields does not write T; 0/T remains uniform T_atm. "
            "blastFoam reconstructs T from p,rho via initializeEnergy."
        ),
        "expected_e_source_J_kg": st.e_source,
        "reconstructed_e_max_J_kg": e_max,
        "e_rel_error": e_max / st.e_source - 1.0,
        "expected_T_source_K": st.t_source,
        "reconstructed_T_from_e_max_K": t_max,
        "T_rel_error": t_max / st.t_source - 1.0,
        "solver_log_first_max_T_K": 6262.92,
        "solver_log_T_rel_error": 6262.92 / st.t_source - 1.0,
        "p_equals_gamma_minus_1_rho_e_max_rel_error": eos_err,
        "source_e_values_unique": sorted({round(e[i], 3) for i in src})[:8],
        "source_T_values_unique": sorted({round(t_from_e[i], 4) for i in src})[:8],
        "e_initial_J_kg": st.e_initial_j_per_kg,
        "E_charge_J_kg": st.e_detonation_added_j_per_kg,
        "identity_e_source": st.e_initial_j_per_kg + st.e_detonation_added_j_per_kg,
    }
    dest = os.path.join(os.path.dirname(ZERO), "..", "phase_c_te_check.json")
    dest = os.path.normpath(dest)
    with open(dest, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
