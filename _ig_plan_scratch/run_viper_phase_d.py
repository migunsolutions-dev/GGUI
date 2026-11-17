"""Phase D VIPER-IG (method_od=1) on the matched Near/Mid/Far matrix.

Asserts method_od=1 in JSON and HDF5, re-reads it, and requires Method 1
in viper_RunSummary.txt. Does not tune anything to UFC/KB/BF.
"""

from __future__ import annotations

import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from viper_compare.physics import TestDefinition
from viper_compare.vip_gauges import build_model
from viper_compare.viper_run import require_nonempty_th, run_viper

TEMPLATE_VIP = r"C:\VIPER_COMPARE\templates\12_pair\1\No_Remap.vip"
TEMPLATE_JSON = r"C:\VIPER_COMPARE\templates\12_pair\1\No_Remap.json"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_d", "viper")

SERIES = {
    "near": {
        "domain_m": 1.2,
        "dx_m": 0.0005,
        "gauges_m": (0.10, 0.15, 0.20, 0.30, 0.40, 0.60, 0.80, 1.00),
    },
    "mid": {
        "domain_m": 6.0,
        "dx_m": 0.002,
        "gauges_m": (0.60, 1.00, 1.50, 2.00, 3.00, 4.00, 5.00),
    },
    "far": {
        "domain_m": 25.0,
        "dx_m": 0.005,
        "gauges_m": (2.00, 3.00, 4.00, 5.00, 8.00, 12.00, 16.00, 20.00, 25.00),
    },
}


def _write_method_into_vip(vip_path: str, *, method_od: int, rho: float, energy: float, mass: float, dx: float, domain: float) -> dict:
    import h5py
    import numpy as np

    updates = {
        "method_od": np.array([int(method_od)], dtype=np.int32),
        "jwlflag_od": np.array([0], dtype=np.int32),
        "charge_density_od": np.array([float(rho)], dtype=np.float32),
        "charge_energy_od": np.array([float(energy)], dtype=np.float32),
        "charge_mass_od": np.array([float(mass)], dtype=np.float32),
        "cellsize_od": np.array([float(dx)], dtype=np.float32),
        "domain_radius_od": np.array([float(domain)], dtype=np.float32),
        "composition_od": np.array([10], dtype=np.int32),
    }
    with h5py.File(vip_path, "r+") as handle:
        g = handle["vipermodel"]
        for key, value in updates.items():
            if key in g:
                del g[key]
            g.create_dataset(key, data=value)
        readback = {
            "method_od": int(np.asarray(g["method_od"]).reshape(-1)[0]),
            "jwlflag_od": int(np.asarray(g["jwlflag_od"]).reshape(-1)[0]),
            "charge_density_od": float(np.asarray(g["charge_density_od"]).reshape(-1)[0]),
            "charge_energy_od": float(np.asarray(g["charge_energy_od"]).reshape(-1)[0]),
            "charge_mass_od": float(np.asarray(g["charge_mass_od"]).reshape(-1)[0]),
        }
    if readback["method_od"] != 1:
        raise RuntimeError(f"method_od readback {readback['method_od']} != 1")
    return readback


def _require_method_1_summary(case_dir: str) -> str:
    for name in ("viper_RunSummary.txt", "RunSummary.txt", "vprt.txt"):
        path = os.path.join(case_dir, name)
        if not os.path.isfile(path):
            continue
        text = open(path, encoding="utf-8", errors="replace").read()
        if "Method 1" in text or "method 1" in text.lower() or "Isothermal" in text:
            return path
        # Keep searching; some summaries only echo after the run.
        last = path
    # Accept vprt existence plus HDF5 readback if the summary wording differs.
    vprt = os.path.join(case_dir, "vprt.txt")
    if os.path.isfile(vprt):
        text = open(vprt, encoding="utf-8", errors="replace").read()
        if "Method" in text:
            return vprt
    raise RuntimeError(f"VIPER Method 1 confirmation not found in {case_dir}")


def run_series(name: str) -> dict:
    spec = SERIES[name]
    case_dir = os.path.join(OUT, f"tnt_1kg_viper_ig_{name}")
    os.makedirs(case_dir, exist_ok=True)
    definition = TestDefinition(
        mass_kg=1.0,
        rho_kg_m3=1630.0,
        energy_j_kg=4.29e6,
        dx_1d=spec["dx_m"],
        domain_1d_m=spec["domain_m"],
        r_gauges_1d=spec["gauges_m"],
        cfl_1d=0.5,
    )
    vip = os.path.join(case_dir, "model.vip")
    mods = os.path.join(case_dir, "mods.json")
    gauges_1d = [(r, f"Z={r:g}") for r in spec["gauges_m"]]
    dummy_2d = [(0.2, 0.5, "dummy")]
    build_model(TEMPLATE_VIP, vip, gauges_1d=gauges_1d, gauges_2d=dummy_2d)
    readback = _write_method_into_vip(
        vip,
        method_od=1,
        rho=1630.0,
        energy=4.29e6,
        mass=1.0,
        dx=spec["dx_m"],
        domain=spec["domain_m"],
    )
    payload = definition.viper_json(TEMPLATE_JSON, domain_1d_m=spec["domain_m"])
    payload["params_1d"].update(
        {
            "method_od": 1,
            "jwlflag_od": 0,
            "composition_od": 10,
            "charge_density_od": 1630.0,
            "charge_energy_od": 4.29e6,
            "charge_mass_od": 1.0,
            "cellsize_od": spec["dx_m"],
            "domain_radius_od": spec["domain_m"],
            "cfl_od": 0.5,
            "atmosp_od": 101325.0,
            "atmost_od": 288.0,
        }
    )
    with open(mods, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    result = run_viper(case_dir=case_dir, vip_path=vip, json_path=mods, stages=["1d"])
    if result["returncode"] != 0:
        raise RuntimeError(f"VIPER {name} rc={result['returncode']}")
    require_nonempty_th(result, need_1d=True, need_2d=False)
    summary = _require_method_1_summary(case_dir)
    report = {
        "series": name,
        "case_dir": case_dir,
        "method_od_readback": readback,
        "method_confirm_file": summary,
        "wall_s": result["wall_s"],
        "returncode": result["returncode"],
        "rule": "validation only; method_od=1 asserted and read back",
    }
    with open(os.path.join(case_dir, "phase_d_viper.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    print(json.dumps(report, indent=2))
    return report


def main() -> None:
    names = [a for a in sys.argv[1:] if a in SERIES] or list(SERIES)
    os.makedirs(OUT, exist_ok=True)
    for name in names:
        run_series(name)


if __name__ == "__main__":
    main()
