"""Generate Phase D 1D BF-IG / BF-JWL V2 cases. Does not run OpenFOAM.

Reference comparisons are validation only. No physical parameter is changed
to improve agreement with UFC, KB, VIPER, IG, legacy JWL, or any waveform.
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from generator_1d import Generator1D
from models import BOUNDARY_1D_TRANSMIT, SOURCE_MODEL_IG, SOURCE_MODEL_JWL, CaseInputs1D
from profiles import compute_recommended_1d, get_profile

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_d")

TNT_1D_PROPS = {
    "rho": 1630.0,
    "A": 371.2e9,
    "B": 3.23e9,
    "R1": 4.15,
    "R2": 0.95,
    "omega": 0.30,
    "E0": 4.29e6,
}

# Plan §17. W=1 kg so Z is numerically R in metres.
SERIES = {
    "near": {
        "radius_m": 1.2,
        "cell_size_m": 0.0005,
        "end_time_s": 1.5e-3,
        "gauges_m": (0.10, 0.15, 0.20, 0.30, 0.40, 0.60, 0.80, 1.00),
    },
    "mid": {
        "radius_m": 6.0,
        "cell_size_m": 0.002,
        "end_time_s": 1.5e-2,
        "gauges_m": (0.60, 1.00, 1.50, 2.00, 3.00, 4.00, 5.00),
    },
    "far": {
        "radius_m": 25.0,
        "cell_size_m": 0.005,
        "end_time_s": 1.0e-1,
        "gauges_m": (2.00, 3.00, 4.00, 5.00, 8.00, 12.00, 16.00, 20.00, 25.00),
    },
}

RESOLUTION_DX_IG = (0.004, 0.002, 0.001, 0.0005, 0.00025)
RESOLUTION_DX_JWL = (0.002, 0.001, 0.0005)
RESOLUTION_GAUGES = (0.30, 0.60, 1.00)


def _inputs(source_model: str, radius: float, cell: float, end_time: float, gauges, mass_kg: float = 1.0) -> CaseInputs1D:
    return CaseInputs1D(
        radius=radius,
        cell_size=cell,
        p_atm=101325.0,
        t_atm=288.0,
        mass_kg=float(mass_kg),
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        material_props=dict(TNT_1D_PROPS),
        max_cfl=0.5,
        end_time_s=end_time,
        material_name="TNT",
        source_model=source_model,
        right_boundary=BOUNDARY_1D_TRANSMIT,
        n_probes=120,
        probe_write_interval_steps=5,
        gauge_locations=tuple((float(r), f"Z={float(r):g}") for r in gauges),
    )


def _generate(root: str, name: str, source_model: str, radius: float, cell: float, end_time: float, gauges, mass_kg: float = 1.0) -> dict:
    inputs = _inputs(source_model, radius, cell, end_time, gauges, mass_kg=mass_kg)
    charge_radius = (3.0 * inputs.mass_kg / (4.0 * 3.141592653589793 * inputs.rho_charge)) ** (1.0 / 3.0)
    rec = compute_recommended_1d(
        radius=radius,
        cell_size=cell,
        charge_radius=charge_radius,
        profile=get_profile("Balanced"),
        max_cfl_from_ui=inputs.max_cfl,
    )
    os.makedirs(root, exist_ok=True)
    case_dir = Generator1D(root).generate(name, inputs, rec)
    return {
        "case_dir": case_dir,
        "source_model": source_model,
        "radius_m": radius,
        "cell_size_m": cell,
        "end_time_s": end_time,
        "r_min_m": rec.r_min,
        "maxCo": rec.maxCo,
        "mass_kg": float(mass_kg),
        "gauges_m": list(gauges),
    }


def generate_matrix(series_names=None) -> dict:
    selected = tuple(series_names or SERIES.keys())
    records = []
    for series in selected:
        spec = SERIES[series]
        for model, tag in ((SOURCE_MODEL_IG, "ig"), (SOURCE_MODEL_JWL, "jwl")):
            records.append(
                _generate(
                    os.path.join(OUT, "matrix", series),
                    f"tnt_1kg_{tag}_{series}",
                    model,
                    spec["radius_m"],
                    spec["cell_size_m"],
                    spec["end_time_s"],
                    spec["gauges_m"],
                )
            )
    return {"kind": "scaled_distance_matrix", "cases": records}


MASS_GAUGES_Z = (0.30, 0.60, 1.00, 2.00, 4.00)
# Series A W=1 reference: covers Z=4, mid-like dx, scale-invariant after W**(1/3).
MASS_A_REF = {"radius_m": 5.0, "cell_size_m": 0.002, "end_time_s": 1.2e-2}
MASS_B_DX = 0.001


def generate_mass_scaling() -> dict:
    records = []
    for w in (0.1, 1.0, 10.0):
        scale = w ** (1.0 / 3.0)
        gauges = tuple(z * scale for z in MASS_GAUGES_Z)
        rec_a = _generate(
            os.path.join(OUT, "mass", "series_a"),
            f"tnt_{w:g}kg_ig_A",
            SOURCE_MODEL_IG,
            MASS_A_REF["radius_m"] * scale,
            MASS_A_REF["cell_size_m"] * scale,
            MASS_A_REF["end_time_s"] * scale,
            gauges,
            mass_kg=w,
        )
        rec_a["mass_kg"] = w
        rec_a["series"] = "A"
        records.append(rec_a)
        rec_b = _generate(
            os.path.join(OUT, "mass", "series_b"),
            f"tnt_{w:g}kg_ig_B",
            SOURCE_MODEL_IG,
            max(2.0, 4.5 * scale),
            MASS_B_DX,
            max(6.0e-3, 1.2e-2 * scale),
            gauges,
            mass_kg=w,
        )
        rec_b["mass_kg"] = w
        rec_b["series"] = "B"
        records.append(rec_b)
    return {"kind": "mass_scaling", "cases": records}


def generate_resolution() -> dict:
    records = []
    for dx in RESOLUTION_DX_IG:
        records.append(
            _generate(
                os.path.join(OUT, "resolution", "ig"),
                f"tnt_1kg_ig_dx{dx*1000:g}mm",
                SOURCE_MODEL_IG,
                1.2,
                dx,
                1.5e-3,
                RESOLUTION_GAUGES,
            )
        )
    for dx in RESOLUTION_DX_JWL:
        records.append(
            _generate(
                os.path.join(OUT, "resolution", "jwl"),
                f"tnt_1kg_jwl_dx{dx*1000:g}mm",
                SOURCE_MODEL_JWL,
                1.2,
                dx,
                1.5e-3,
                RESOLUTION_GAUGES,
            )
        )
    return {"kind": "resolution", "cases": records}


def main() -> None:
    wanted = [arg for arg in sys.argv[1:] if arg in {"matrix", "near", "mid", "far", "resolution", "mass"}]
    if not wanted:
        wanted = ["near"]
    payload = {"rule": "validation only; do not retune physics", "generated": []}
    if "matrix" in wanted:
        payload["generated"].append(generate_matrix())
    else:
        series = [name for name in ("near", "mid", "far") if name in wanted]
        if series:
            payload["generated"].append(generate_matrix(series))
    if "resolution" in wanted:
        payload["generated"].append(generate_resolution())
    if "mass" in wanted:
        payload["generated"].append(generate_mass_scaling())
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "phase_d_generated.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
