"""Prepare the 20 kg TNT / 20 m / 0.005 m 1D pair: GGUI case + VIPER model.

Does not change production numerics. VIPER is an external reference.
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from models import BOUNDARY_1D_TERMINATE, CaseInputs1D, RUN_MODE_TERMINATE, SOURCE_MODEL_JWL
from profiles import compute_recommended_1d, get_profile
from generator_1d import Generator1D
from viper_compare.ggui_run import generate_case
from viper_compare.vip_gauges import build_model

WORK = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work"
OUT = Path(r"C:\VIPER_COMPARE\20261117_tnt20_20m")
BASE_VIP = Path(
    r"C:\Program Files\viperblast_1.31\examples"
    r"\Example07_Kingery_comparisons_JWLAB\Kingery_comparisons_JWLr01dr01.vip"
)
# Fallback if the example is missing.
ALT_VIP = (
    ROOT
    / "_ig_plan_scratch"
    / "phase_d"
    / "viper"
    / "tnt_1kg_viper_ig_near"
    / "model.vip"
)

MASS = 20.0
RHO = 1630.0
ENERGY = 4.29e6
DX = 0.005
DOMAIN = 20.0
CFL = 0.50
END_S = 0.12  # GUI default 0.025 s cannot reach 20 m
P_ATM = 101325.0
T_ATM = 288.0
GAUGES = (2.0, 5.0, 8.0, 10.0, 15.0, 18.0)

TNT_TAB = {
    "rho": RHO,
    "A": 371.2e9,
    "B": 3.23e9,
    "R1": 4.15,
    "R2": 0.95,
    "omega": 0.30,
    "E0": ENERGY,
}


def charge_radius(mass: float, rho: float) -> float:
    return (3.0 * mass / (4.0 * math.pi * rho)) ** (1.0 / 3.0)


def geometry_report(rec, inputs) -> dict:
    R = charge_radius(MASS, RHO)
    axis_eps, cone_half, wedge_half = Generator1D.wedge_angles(inputs)
    r_min = rec.r_min
    r_mesh = Generator1D.source_domain_radius_m(inputs)
    n_r = max(20, int((r_mesh - r_min) / DX))
    l_axis = r_min * math.sin(axis_eps) * (2.0 * wedge_half)
    l_theta = r_min * (cone_half - axis_eps)
    dt_radial = CFL * DX / 1500.0
    dt_axis = CFL * l_axis / 1500.0
    return {
        "charge_radius_m": R,
        "r_min_m": r_min,
        "mesh_outer_m": r_mesh,
        "user_radius_m": DOMAIN,
        "n_radial_cells": n_r,
        "viper_cells_from_origin": int(DOMAIN / DX),
        "missing_mass_frac": (r_min / R) ** 3,
        "axis_eps_rad": axis_eps,
        "cone_half_rad": cone_half,
        "wedge_half_rad": wedge_half,
        "L_radial_m": DX,
        "L_axis_face_m": l_axis,
        "L_theta_m": l_theta,
        "dt0": rec.dt0,
        "maxCo": rec.maxCo,
        "maxDeltaT": rec.maxDeltaT,
        "dt_if_radial_cfl_u+c_1500": dt_radial,
        "dt_if_axis_cfl_u+c_1500": dt_axis,
        "axis_vs_radial_dt_ratio": dt_axis / dt_radial,
        "end_time_s": END_S,
        "gui_default_end_time_s": 0.025,
        "note_end_time": "GUI default 0.025 s is below acoustic 20 m / 340 m/s = 0.059 s.",
    }


def viper_params() -> dict:
    return {
        "atmosp_od": P_ATM,
        "atmost_od": T_ATM,
        "cellsize_od": DX,
        "cfl_od": CFL,
        "charge_density_od": RHO,
        "charge_energy_od": 4294480.0,
        "charge_mass_od": MASS,
        "composition_od": 10,
        "domain_radius_od": DOMAIN,
        "jwl_od_a1": 371200000000.0,
        "jwl_od_a2": 3231000064.0,
        "jwl_od_r1": 4.15,
        "jwl_od_r2": 0.95,
        "jwl_od_omega": 0.30,
        "jwl_od_e0": 4294480.0,
        "jwl_od_rho": RHO,
        "jwl_od_dcj": 6930.0,
        "jwl_od_pcj": 2.1e10,
        "jwl_od_abefact": 1.0,
        "jwl_od_abetime": 1.0,
        "method_od": 2,
        "jwlflag_od": 0,
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "viper").mkdir(exist_ok=True)
    (OUT / "ggui").mkdir(exist_ok=True)
    (OUT / "report").mkdir(exist_ok=True)

    inputs = CaseInputs1D(
        radius=DOMAIN,
        cell_size=DX,
        p_atm=P_ATM,
        t_atm=T_ATM,
        mass_kg=MASS,
        rho_charge=RHO,
        energy_j_per_kg=ENERGY,
        material_props=dict(TNT_TAB),
        max_cfl=CFL,
        end_time_s=END_S,
        write_interval_s=0.0,
        n_probes=200,
        probe_write_interval_steps=25,
        wedge_angle_deg=15.0,
        cone_half_angle_deg=12.0,
        axis_epsilon=0.10,
        right_boundary=BOUNDARY_1D_TERMINATE,
        probe_fields=("p", "impulse"),
        enable_impulse=True,
        gauge_locations=tuple((r, f"G1D_R{r:.0f}") for r in GAUGES),
        material_name="TNT",
        stop_mode=RUN_MODE_TERMINATE,
        stop_radius_m=DOMAIN,
        remap_for_2d=False,
        source_model=SOURCE_MODEL_JWL,
    )
    rec = compute_recommended_1d(
        radius=DOMAIN,
        cell_size=DX,
        charge_radius=charge_radius(MASS, RHO),
        profile=get_profile("Balanced"),
        max_cfl_from_ui=CFL,
    )
    geo = geometry_report(rec, inputs)
    (OUT / "report" / "geometry.json").write_text(json.dumps(geo, indent=2), encoding="utf-8")
    print(json.dumps(geo, indent=2), flush=True)

    src_vip = str(BASE_VIP if BASE_VIP.is_file() else ALT_VIP)
    vip_path = OUT / "viper" / "tnt20_20m.vip"
    json_path = OUT / "viper" / "tnt20_20m.json"
    gauges_1d = [(r, f"G1D_R{r:.0f}") for r in GAUGES]
    gauges_2d = [(r, 1.0, f"G2D_R{r:.0f}") for r in GAUGES[:3]]
    build_model(src_vip, str(vip_path), gauges_1d=gauges_1d, gauges_2d=gauges_2d)
    payload = {
        "VIPER_JSON": True,
        "VIPER_JSON_VERSION_MAJOR": 1,
        "VIPER_JSON_VERSION_MINOR": 20,
        "VIPER_JSON_VERSION_PATCH": 4,
        "params_1d": viper_params(),
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"VIPER vip={vip_path}", flush=True)
    print(f"VIPER json={json_path}", flush=True)
    print(f"VIPER src={src_vip}", flush=True)

    gen = generate_case(prefix="TNT20_1D", inputs=inputs)
    (OUT / "ggui" / "generate.json").write_text(json.dumps(gen, indent=2), encoding="utf-8")
    print(json.dumps(gen, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
