"""Compare post-setFields 0/p and 0/rho against the IG audit. No JWL comparison."""

from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

CASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_c_ig", "tnt_1kg_ig")
EXPECTED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_c_ig", "phase_c_expected.json")


def _field_values(path: str) -> list[float]:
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
    raise RuntimeError(f"Could not parse internalField in {path}")


def _max_min(path: str) -> tuple[float, float]:
    values = _field_values(path)
    return max(values), min(values)


def main() -> int:
    expected = json.load(open(EXPECTED, encoding="utf-8"))
    audit = expected["audit"]
    init = audit["initialized_state"]
    cons = audit["conservation"]
    zero = os.path.join(CASE, "0.setFields")
    if not os.path.isdir(zero):
        zero = os.path.join(CASE, "0")
    p_max, p_min = _max_min(os.path.join(zero, "p"))
    rho_max, rho_min = _max_min(os.path.join(zero, "rho"))
    p_exp = float(init["p_source_Pa"])
    rho_exp = float(init["rho_source_kg_m3"])
    p_err = abs(p_max / p_exp - 1.0)
    rho_err = abs(rho_max / rho_exp - 1.0)
    n_source = sum(1 for v in _field_values(os.path.join(zero, "p")) if v > 10.0 * 101325.0)
    report = {
        "zero_dir": zero,
        "p_max": p_max,
        "p_min": p_min,
        "p_source_expected": p_exp,
        "p_max_rel_error": p_err,
        "rho_max": rho_max,
        "rho_min": rho_min,
        "rho_source_expected": rho_exp,
        "rho_max_rel_error": rho_err,
        "measured_source_cells": n_source,
        "predicted_source_cells": audit["source_region"]["n_source_cells"],
        "E_initial_sensible_J": cons["E_initial_sensible_J"],
        "E_detonation_added_J": cons["E_detonation_added_J"],
        "E_final_internal_J": cons["E_final_internal_J"],
        "DeltaE_J": cons["DeltaE_J"],
        "DeltaE_error_rel": cons["DeltaE_error_rel"],
        "pass_pressure": p_err < 1.0e-5,
        "pass_density": rho_err < 1.0e-5,
        "pass_cells": n_source == audit["source_region"]["n_source_cells"],
    }
    dest = os.path.join(os.path.dirname(EXPECTED), "phase_c_reconcile.json")
    with open(dest, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2))
    ok = report["pass_pressure"] and report["pass_density"] and report["pass_cells"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
