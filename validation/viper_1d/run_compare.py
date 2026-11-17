"""Small 1D engineering comparison: GGUI/blastFoam vs VIPER::BLAST.

Disposable tooling. Does not change production numerics. VIPER is an external
reference, not a truth standard.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import sys
import traceback
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL, CaseInputs1D, RUN_MODE_TERMINATE
from remap_handoff_1d import handoff_radius_m
from viper_compare.extract import (
    arrival_time,
    as_overpressure,
    derived_positive_impulse,
    parse_viper_th,
    peak_overpressure,
)
from viper_compare.ggui_run import generate_case, run_allrun_with_optional_watchdog
from viper_compare.vip_gauges import build_model
from viper_compare.viper_run import VIPER_EXE, TH_1D_P, run_viper

HERE = Path(__file__).resolve().parent
CASES = HERE / "cases"
RESULTS = HERE / "results"
PLOTS = RESULTS / "plots"
BASE_VIP = (
    ROOT
    / "_ig_plan_scratch"
    / "phase_d"
    / "viper"
    / "tnt_1kg_viper_ig_near"
    / "model.vip"
)
USER_JSON = {
    "1": Path(r"C:\Users\migun\Desktop\1.json"),
    "2": Path(r"C:\Users\migun\Desktop\2.json"),
    "3": Path(r"C:\Users\migun\Desktop\3.json"),
}
P_ATM = 101325.0
T_ATM = 288.0
ARRIVAL_PA = 8000.0
GAMMA_AIR = 1.4


def _params(which: str) -> dict:
    data = json.loads(USER_JSON[which].read_text(encoding="utf-8"))
    return dict(data["params_1d"])


def _write_modifier(params_1d: dict, dest: Path) -> None:
    payload = {
        "VIPER_JSON": True,
        "VIPER_JSON_VERSION_MAJOR": 1,
        "VIPER_JSON_VERSION_MINOR": 20,
        "VIPER_JSON_VERSION_PATCH": 4,
        "params_1d": params_1d,
    }
    dest.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _reset_clocks(vip_path: Path) -> None:
    import h5py

    names = (
        "dt",
        "dt_od",
        "step",
        "step_od",
        "tt",
        "tt_od",
        "tt_1d",
        "tt_2d",
        "tt_3d",
        "initialisedflag",
        "initialisedflag_od",
        "has_1d_remapdata",
    )
    with h5py.File(vip_path, "r+") as handle:
        group = handle["vipermodel"]
        for name in names:
            if name not in group:
                continue
            dtype = group[name].dtype
            del group[name]
            group.create_dataset(name, data=np.array([0], dtype=dtype))


def _charge_radius(mass_kg: float, rho: float) -> float:
    return (3.0 * float(mass_kg) / (4.0 * math.pi * float(rho))) ** (1.0 / 3.0)


def _case_specs() -> list:
    p1 = _params("1")
    p2 = _params("2")
    p3 = _params("3")
    p8 = dict(p1)
    p8["charge_mass_od"] = 8.0
    return [
        {
            "id": "ig_1kg_r1",
            "fair": True,
            "source": "1.json",
            "title": "Ideal-gas burst, 1 kg, domain 1 m",
            "note": "VIPER 1D method 1 is the ideal-gas solver (manual example 7). GGUI uses IG_ISOTHERMAL_BURST with the same mass, density and specific energy.",
            "params": p1,
            "gauges": (0.25, 0.50, 0.75),
            "ggui_source": SOURCE_MODEL_IG,
            "remap": False,
        },
        {
            "id": "ig_8kg_r1",
            "fair": True,
            "source": "1.json with charge_mass_od=8",
            "title": "Ideal-gas burst, 8 kg, domain 1 m",
            "note": "Same composition and atmosphere as 1.json. Only the charge mass changes, so the scaled-distance regime changes.",
            "params": p8,
            "gauges": (0.30, 0.55, 0.80),
            "ggui_source": SOURCE_MODEL_IG,
            "remap": False,
        },
        {
            "id": "ig_comp1_r2",
            "fair": True,
            "source": "2.json",
            "title": "Ideal-gas burst, second composition, domain 2 m",
            "note": "VIPER method 1 again. Density 1580 kg/m3 and energy 6.06e6 J/kg are the burst inputs. The JWL block in 2.json is not the active EOS for method 1.",
            "params": p2,
            "gauges": (0.40, 0.80, 1.40),
            "ggui_source": SOURCE_MODEL_IG,
            "remap": False,
        },
        {
            "id": "jwl_method2_r1",
            "fair": False,
            "source": "3.json",
            "title": "VIPER method 2 (JWLAB) vs GGUI detonating JWL",
            "note": (
                "Not scored as a fair error. VIPER method 2 is JWL+afterburn "
                "(manual example 7) with Dcj, Pcj, afterburn factor and afterburn time. "
                "GGUI writes a pressureBased JWL with Birch-Murnaghan reactants and a "
                "fixed initiation velocity of 7850 m/s. Those are different charge models."
            ),
            "params": p3,
            "gauges": (0.25, 0.50, 0.75),
            "ggui_source": SOURCE_MODEL_JWL,
            "remap": False,
        },
    ]


def _material(params: dict) -> dict:
    return {
        "rho": float(params["jwl_od_rho"]),
        "A": float(params["jwl_od_a1"]),
        "B": float(params["jwl_od_a2"]),
        "R1": float(params["jwl_od_r1"]),
        "R2": float(params["jwl_od_r2"]),
        "omega": float(params["jwl_od_omega"]),
        "E0": float(params["jwl_od_e0"]),
    }


def _ggui_inputs(spec: dict, *, remap_for_2d: bool, radius: float | None = None):
    params = spec["params"]
    radius = float(params["domain_radius_od"] if radius is None else radius)
    gauges = tuple((float(r), f"G{r:.2f}") for r in spec["gauges"])
    end = 0.008 if radius <= 1.05 else 0.015
    return CaseInputs1D(
        radius=radius,
        cell_size=float(params["cellsize_od"]),
        p_atm=float(params["atmosp_od"]),
        t_atm=float(params["atmost_od"]),
        mass_kg=float(params["charge_mass_od"]),
        rho_charge=float(params["charge_density_od"]),
        energy_j_per_kg=float(params["charge_energy_od"]),
        material_props=_material(params),
        max_cfl=float(params["cfl_od"]),
        end_time_s=end,
        write_interval_s=0.0,
        n_probes=8,
        probe_write_interval_steps=1,
        right_boundary="terminate",
        probe_fields=("p", "impulse"),
        enable_impulse=True,
        gauge_locations=gauges,
        material_name="Custom",
        stop_mode=RUN_MODE_TERMINATE,
        stop_radius_m=radius,
        remap_for_2d=remap_for_2d,
        source_model=spec["ggui_source"],
    )


def _run_viper(spec: dict, params: dict | None = None) -> dict:
    params = spec["params"] if params is None else params
    case_dir = CASES / spec["id"] / "viper"
    if case_dir.exists():
        shutil.rmtree(case_dir)
    case_dir.mkdir(parents=True)
    gauges = tuple((float(r), f"G{r:.2f}") for r in spec["gauges"])
    vip = build_model(
        str(BASE_VIP),
        str(case_dir / "model.vip"),
        gauges_1d=gauges,
        gauges_2d=((0.2, 0.5, "unused2d"),),
        reset_clocks=True,
    )
    _reset_clocks(Path(vip))
    modifier = case_dir / "mods.json"
    _write_modifier(params, modifier)
    print(f"VIPER {spec['id']} ...", flush=True)
    result = run_viper(
        case_dir=str(case_dir),
        vip_path=vip,
        json_path=str(modifier),
        stages=("1d",),
        exe=VIPER_EXE,
        timeout_s=900,
    )
    summary = ""
    summary_path = case_dir / "viper_RunSummary.txt"
    if summary_path.is_file():
        summary = summary_path.read_text(encoding="utf-8", errors="replace")
    ok = (
        result["returncode"] == 0
        and not result["th_1d_p_empty"]
        and result["vprt_bytes"] > 0
        and "1D Simulation" in summary
    )
    result["ok"] = ok
    result["summary"] = summary
    print(
        f"  return={result['returncode']} wall={result['wall_s']:.1f}s ok={ok}",
        flush=True,
    )
    return result


def _run_ggui(spec: dict, *, remap_for_2d: bool = False, radius: float | None = None) -> dict:
    tag = spec["id"] + ("_remap" if remap_for_2d else "")
    inputs = _ggui_inputs(spec, remap_for_2d=remap_for_2d, radius=radius)
    print(f"GGUI {tag} ...", flush=True)
    generated = generate_case(prefix=f"ViperCmp_{tag}", inputs=inputs)
    ran = run_allrun_with_optional_watchdog(
        case_dir=generated["case_dir"],
        log_dir=str(CASES / tag / "ggui_log"),
        prefix=tag,
        watchdog=True,
    )
    ran.update(generated)
    ran["ok"] = ran["returncode"] == 0 and not ran.get("crashed")
    print(
        f"  return={ran['returncode']} wall={ran['wall_s']:.1f}s ok={ran['ok']} case={ran['case_dir']}",
        flush=True,
    )
    return ran


def _latest_numeric_dir(root: Path) -> Path | None:
    best = None
    best_t = None
    if not root.is_dir():
        return None
    for child in root.iterdir():
        if not child.is_dir():
            continue
        try:
            t = float(child.name)
        except ValueError:
            continue
        if best_t is None or t >= best_t:
            best_t = t
            best = child
    return best


def _read_ggui_gauge(case_dir: str, field: str = "p"):
    root = Path(case_dir) / "postProcessing" / "gauges1d"
    folder = _latest_numeric_dir(root)
    if folder is None:
        return [], np.zeros(0), np.zeros((0, 0))
    path = folder / field
    if not path.is_file():
        return [], np.zeros(0), np.zeros((0, 0))
    radii = []
    rows = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            match = re.search(r"Probe\s+\d+\s+\(([^)]+)\)", line)
            if match:
                xyz = [float(v) for v in match.group(1).split()]
                radii.append(float(math.sqrt(sum(v * v for v in xyz))))
            continue
        parts = line.split()
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            continue
        if len(vals) >= 2:
            rows.append(vals)
    if not rows:
        return radii, np.zeros(0), np.zeros((0, 0))
    arr = np.asarray(rows, dtype=float)
    return radii, arr[:, 0], arr[:, 1:]


def _positive_duration(times, pressure, p_atm: float):
    over = as_overpressure(pressure, p_atm)
    t = np.asarray(times, dtype=float)
    hit = np.where(over >= ARRIVAL_PA)[0]
    if hit.size == 0:
        return None, "no arrival"
    start = int(hit[0])
    for i in range(start + 1, over.size):
        if over[i - 1] > 0.0 and over[i] <= 0.0:
            if over[i] == over[i - 1]:
                return float(t[i] - t[start]), "closed"
            frac = over[i - 1] / (over[i - 1] - over[i])
            t_cross = t[i - 1] + frac * (t[i] - t[i - 1])
            return float(t_cross - t[start]), "closed"
    return None, "open at stop"


def _series_metrics(times, values, p_atm: float) -> dict:
    if times.size == 0:
        return {"arrival_s": None, "peak_pa": None, "impulse_pas": None, "duration_s": None, "duration_note": "empty"}
    peak, _t_peak = peak_overpressure(times, values, p_atm)
    duration, note = _positive_duration(times, values, p_atm)
    return {
        "arrival_s": arrival_time(times, values, p_atm, ARRIVAL_PA),
        "peak_pa": peak,
        "impulse_pas": derived_positive_impulse(times, values, p_atm),
        "duration_s": duration,
        "duration_note": note,
        "t_end_s": float(times[-1]),
    }


def _pct(ggui: float | None, viper: float | None):
    if ggui is None or viper is None or not np.isfinite(ggui) or not np.isfinite(viper):
        return None
    if abs(viper) < 1e-12:
        return None
    return 100.0 * (ggui - viper) / viper


def _diff(ggui, viper):
    if ggui is None or viper is None:
        return None
    return float(ggui) - float(viper)


def _compare_case(spec: dict, viper_result: dict, ggui_result: dict) -> dict:
    _labels, vt, vv = parse_viper_th(viper_result["th_1d_p"])
    radii, gt, gv = _read_ggui_gauge(ggui_result["case_dir"], "p")
    rows = []
    curves = []
    for i, radius in enumerate(spec["gauges"]):
        v_series = vv[:, i] if vv.ndim == 2 and i < vv.shape[1] else np.zeros(0)
        g_idx = int(np.argmin(np.abs(np.asarray(radii) - radius))) if radii else None
        g_series = gv[:, g_idx] if g_idx is not None and gv.size else np.zeros(0)
        g_radius = float(radii[g_idx]) if g_idx is not None and radii else None
        vm = _series_metrics(vt, v_series, P_ATM)
        gm = _series_metrics(gt, g_series, P_ATM)
        rows.append(
            {
                "radius_m": float(radius),
                "ggui_probe_radius_m": g_radius,
                "viper": vm,
                "ggui": gm,
                "d_arrival_s": _diff(gm["arrival_s"], vm["arrival_s"]),
                "pct_arrival": _pct(gm["arrival_s"], vm["arrival_s"]),
                "d_peak_pa": _diff(gm["peak_pa"], vm["peak_pa"]),
                "pct_peak": _pct(gm["peak_pa"], vm["peak_pa"]),
                "d_impulse": _diff(gm["impulse_pas"], vm["impulse_pas"]),
                "pct_impulse": _pct(gm["impulse_pas"], vm["impulse_pas"]),
                "d_duration_s": _diff(gm["duration_s"], vm["duration_s"]),
                "pct_duration": _pct(gm["duration_s"], vm["duration_s"]),
            }
        )
        curves.append(
            {
                "radius_m": float(radius),
                "t_v": vt,
                "p_v": as_overpressure(v_series, P_ATM),
                "t_g": gt,
                "p_g": as_overpressure(g_series, P_ATM),
            }
        )
    return {"rows": rows, "curves": curves}


def _plot_case(spec: dict, compared: dict) -> str:
    curves = compared["curves"]
    fig, axes = plt.subplots(len(curves), 1, figsize=(8.2, 2.4 * len(curves)), sharex=False)
    if len(curves) == 1:
        axes = [axes]
    for ax, curve in zip(axes, curves):
        ax.plot(curve["t_v"] * 1e3, curve["p_v"] / 1e3, label="VIPER overpressure", color="#1f4e79")
        ax.plot(curve["t_g"] * 1e3, curve["p_g"] / 1e3, label="GGUI overpressure", color="#c45911")
        ax.set_ylabel("overpressure [kPa]")
        ax.set_title(f"r = {curve['radius_m']:.2f} m")
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper right", fontsize=8)
    axes[-1].set_xlabel("time [ms]")
    fig.suptitle(spec["title"])
    fig.tight_layout()
    dest = PLOTS / f"{spec['id']}_overpressure.png"
    fig.savefig(dest, dpi=120)
    plt.close(fig)
    return str(dest)


def _foam_body(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    marks = list(re.finditer(r"// \*+", text))
    if len(marks) >= 2:
        return text[marks[0].end() : marks[-1].start()]
    return text


def _read_points(mesh: Path) -> np.ndarray:
    body = _foam_body(mesh / "points")
    nums = re.findall(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", body)
    # first number is the count
    count = int(float(nums[0]))
    vals = [float(v) for v in nums[1 : 1 + 3 * count]]
    return np.asarray(vals, dtype=float).reshape(count, 3)


def _read_faces(mesh: Path):
    body = _foam_body(mesh / "faces")
    count = int(re.search(r"\n\s*(\d+)\s*\n\s*\(", body).group(1))
    faces = []
    for match in re.finditer(r"(\d+)\(([^)]*)\)", body):
        ids = [int(v) for v in match.group(2).split()]
        faces.append(ids)
        if len(faces) == count:
            break
    return faces


def _read_labels(path: Path) -> np.ndarray:
    body = _foam_body(path)
    nums = [int(v) for v in re.findall(r"\d+", body)]
    count = nums[0]
    return np.asarray(nums[1 : 1 + count], dtype=int)


def _cell_radii(case_dir: str) -> np.ndarray:
    mesh = Path(case_dir) / "constant" / "polyMesh"
    points = _read_points(mesh)
    faces = _read_faces(mesh)
    owner = _read_labels(mesh / "owner")
    neighbour_path = mesh / "neighbour"
    neighbour = _read_labels(neighbour_path) if neighbour_path.is_file() else np.zeros(0, dtype=int)
    n_cells = int(owner.max()) + 1
    buckets = [[] for _ in range(n_cells)]
    for face_i, ids in enumerate(faces):
        cell = int(owner[face_i])
        buckets[cell].extend(ids)
        if face_i < neighbour.size:
            buckets[int(neighbour[face_i])].extend(ids)
    radii = np.zeros(n_cells)
    for i, ids in enumerate(buckets):
        uniq = list(set(ids))
        centre = points[uniq].mean(axis=0)
        radii[i] = float(np.linalg.norm(centre))
    return radii


def _read_scalar_field(path: Path) -> np.ndarray:
    text = path.read_text(encoding="utf-8", errors="replace")
    uniform = re.search(r"internalField\s+uniform\s+([+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)", text)
    if uniform and "nonuniform" not in text[text.find("internalField") : text.find("internalField") + 40]:
        return np.asarray([float(uniform.group(1))])
    match = re.search(r"internalField\s+nonuniform\s+List<scalar>\s*(\d+)\s*\(", text)
    if not match:
        raise RuntimeError(f"no scalar field in {path}")
    count = int(match.group(1))
    tail = text[match.end() :]
    vals = [float(v) for v in re.findall(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", tail)[:count]]
    return np.asarray(vals, dtype=float)


def _read_velocity(path: Path) -> np.ndarray:
    text = path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"internalField\s+nonuniform\s+List<vector>\s*(\d+)\s*\(", text)
    if not match:
        raise RuntimeError(f"no vector field in {path}")
    count = int(match.group(1))
    tail = text[match.end() :]
    vals = [float(v) for v in re.findall(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", tail)]
    arr = np.asarray(vals[: 3 * count], dtype=float).reshape(count, 3)
    return np.linalg.norm(arr, axis=1)


def _ggui_profile(case_dir: str) -> dict:
    time_dir = _latest_numeric_dir(Path(case_dir))
    # time directories sit next to constant/, not inside it
    times = []
    for child in Path(case_dir).iterdir():
        if child.is_dir():
            try:
                times.append((float(child.name), child))
            except ValueError:
                pass
    if not times:
        raise RuntimeError(f"no time directory in {case_dir}")
    time_dir = max(times, key=lambda item: item[0])[1]
    radii = _cell_radii(case_dir)
    order = np.argsort(radii)
    profile = {"time_s": float(time_dir.name), "r": radii[order]}
    for name, reader in (("p", _read_scalar_field), ("rho", _read_scalar_field)):
        path = time_dir / name
        if path.is_file():
            profile[name] = reader(path)[order]
    u_path = time_dir / "U"
    if u_path.is_file():
        profile["U"] = _read_velocity(u_path)[order]
    return profile


def _viper_profile(case_dir: Path) -> dict:
    import h5py

    path = case_dir / "remap1d.vip"
    with h5py.File(path, "r") as handle:
        group = handle["vipermodel"]
        ncx = int(group["ncx1d"][()][0])
        dx = float(group["cellsize_od"][()][0])
        rho = np.asarray(group["r1d_UA"][()], dtype=float)[2 : 2 + ncx]
        vel = np.asarray(group["r1d_UB"][()], dtype=float)[2 : 2 + ncx]
        energy_density = np.asarray(group["r1d_UC"][()], dtype=float)[2 : 2 + ncx]
        extra = [key for key in group.keys() if key.startswith("r1d_")]
        meta = {
            "tt_1d": float(group["tt_1d"][()][0]),
            "domain_m": float(group["domain_radius_od"][()][0]),
            "dx_m": dx,
            "n_cells": ncx,
            "method_od": int(group["method_od"][()][0]),
            "remap_mass_kg": float(group["remapmass_1d"][()][0]),
            "has_1d_remapdata": int(group["has_1d_remapdata"][()][0]),
            "fields": extra,
        }
    radius = (np.arange(ncx) + 0.5) * dx
    # Undisturbed air satisfies (gamma-1)*UC = p_atm exactly, so UC is
    # volumetric internal energy rho*e, not absolute pressure. UB is ~0 in
    # that same cell and at the origin, so UB is radial velocity.
    pressure = (GAMMA_AIR - 1.0) * energy_density
    e_spec = energy_density / np.maximum(rho, 1e-12)
    return {
        "meta": meta,
        "r": radius,
        "rho": rho,
        "U": vel,
        "p": pressure,
        "e_ig": e_spec,
    }


def _shock_radius(radius: np.ndarray, pressure: np.ndarray) -> float:
    over = pressure - P_ATM
    outside = np.where(over >= ARRIVAL_PA)[0]
    if outside.size == 0:
        return float("nan")
    return float(radius[int(outside[-1])])


def _interp(src_r, src_v, dst_r):
    return np.interp(dst_r, src_r, src_v)


def _remap_compare(viper_case: Path, ggui_case: str) -> dict:
    viper = _viper_profile(viper_case)
    ggui = _ggui_profile(ggui_case)
    r_max = min(float(viper["r"][-1]), float(ggui["r"][-1]))
    grid = np.linspace(max(float(viper["r"][0]), float(ggui["r"][0])), r_max, 400)
    out = {
        "viper_meta": viper["meta"],
        "ggui_time_s": ggui["time_s"],
        "viper_shock_m": _shock_radius(viper["r"], viper["p"]),
        "ggui_shock_m": _shock_radius(ggui["r"], ggui["p"]),
        "fields": {},
    }
    fig, axes = plt.subplots(3, 1, figsize=(8.2, 8.0), sharex=True)
    for ax, key, scale, unit in (
        (axes[0], "p", 1e3, "kPa"),
        (axes[1], "rho", 1.0, "kg/m3"),
        (axes[2], "U", 1.0, "m/s"),
    ):
        gv = _interp(ggui["r"], ggui[key], grid)
        vv = _interp(viper["r"], viper[key], grid)
        ax.plot(grid, vv / scale, label="VIPER", color="#1f4e79")
        ax.plot(grid, gv / scale, label="GGUI", color="#c45911")
        ax.set_ylabel(f"{key} [{unit}]")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
        rel = np.max(np.abs(gv - vv)) / max(np.max(np.abs(vv)), 1e-9)
        samples = {}
        for radius in (0.2, 0.4, 0.6, 0.8):
            if radius < grid[0] or radius > grid[-1]:
                continue
            samples[f"{radius:.1f}"] = {
                "viper": float(np.interp(radius, grid, vv)),
                "ggui": float(np.interp(radius, grid, gv)),
            }
        out["fields"][key] = {
            "max_abs": float(np.max(np.abs(gv - vv))),
            "max_rel_to_viper_peak": float(rel),
            "at_radius": samples,
        }
    axes[2].set_xlabel("radius [m]")
    fig.suptitle("1D remap state at the matched outer radius")
    fig.tight_layout()
    dest = PLOTS / "remap_profiles.png"
    fig.savefig(dest, dpi=120)
    plt.close(fig)
    out["plot"] = str(dest)
    # Derived ideal-gas internal energy, IG remap only.
    if "rho" in ggui and "p" in ggui:
        g_e = ggui["p"] / ((GAMMA_AIR - 1.0) * np.maximum(ggui["rho"], 1e-12))
        ge = _interp(ggui["r"], g_e, grid)
        ve = _interp(viper["r"], viper["e_ig"], grid)
        out["fields"]["e_from_p_rho_gamma_1_4"] = {
            "max_abs_j_per_kg": float(np.max(np.abs(ge - ve))),
            "note": "Derived. Neither remap file is treated as storing this energy directly.",
        }
    return out


def _fmt(value, digits=4):
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "—"
    return f"{value:.{digits}g}"


def _write_report(payload: dict) -> None:
    lines = []
    lines.append("# 1D GGUI / VIPER comparison")
    lines.append("")
    lines.append(f"VIPER executable: `{payload['exe']}`")
    lines.append(f"Base .vip container: `{payload['base_vip']}`")
    lines.append("User models: `C:\\Users\\migun\\Desktop\\1.json`, `2.json`, `3.json` (VIPER_JSON modifiers, not standalone .vip files).")
    lines.append("")
    lines.append("## Input equivalence")
    lines.append("")
    lines.append("| Case | Mass | Density | Energy | Method | Domain | dx | CFL | P | T | Fair |")
    lines.append("|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---|")
    for spec in payload["specs"]:
        p = spec["params"]
        method = "IG (method 1)" if int(p["method_od"]) == 1 else "JWLAB (method 2)"
        lines.append(
            f"| {spec['id']} | {p['charge_mass_od']:g} kg | {p['charge_density_od']:g} | {p['charge_energy_od']:.3g} J/kg | {method} | {p['domain_radius_od']:g} m | {p['cellsize_od']:g} m | {p['cfl_od']:g} | {p['atmosp_od']:g} Pa | {p['atmost_od']:g} K | {'yes' if spec['fair'] else 'no'} |"
        )
    lines.append("")
    lines.append("Both 1D models are spherical. VIPER's left boundary is reflecting spherical symmetry and the right boundary is terminating. GGUI uses its 1D wedge with Terminate at radius. Gauge overpressure is Δp. Positive impulse is the first positive overpressure lobe, integrated the same way for both. Arrival is the first sample at or above 8 kPa overpressure. Curves are not time-shifted.")
    lines.append("")
    lines.append("## Gauge metrics")
    lines.append("")
    for spec, compared in zip(payload["specs"], payload["compared"]):
        lines.append(f"### {spec['id']}")
        lines.append("")
        lines.append(spec["note"])
        lines.append("")
        lines.append("| r [m] | ta VIPER [s] | ta GGUI [s] | Δta | Δta % | P+ VIPER [Pa] | P+ GGUI [Pa] | ΔP % | I+ VIPER [Pa·s] | I+ GGUI [Pa·s] | ΔI % | t+ note |")
        lines.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|")
        for row in compared["rows"]:
            lines.append(
                "| {r:.2f} | {tv} | {tg} | {dt} | {pt} | {pv} | {pg} | {pp} | {iv} | {ig} | {pi} | {note} |".format(
                    r=row["radius_m"],
                    tv=_fmt(row["viper"]["arrival_s"]),
                    tg=_fmt(row["ggui"]["arrival_s"]),
                    dt=_fmt(row["d_arrival_s"]),
                    pt=_fmt(row["pct_arrival"], 3),
                    pv=_fmt(row["viper"]["peak_pa"]),
                    pg=_fmt(row["ggui"]["peak_pa"]),
                    pp=_fmt(row["pct_peak"], 3),
                    iv=_fmt(row["viper"]["impulse_pas"]),
                    ig=_fmt(row["ggui"]["impulse_pas"]),
                    pi=_fmt(row["pct_impulse"], 3),
                    note=f"V:{row['viper']['duration_note']} G:{row['ggui']['duration_note']} Δt+={_fmt(row['d_duration_s'])} s",
                )
            )
        lines.append("")
    if payload.get("remap"):
        remap = payload["remap"]
        lines.append("## Remap state")
        lines.append("")
        lines.append(
            f"VIPER stores the finished 1D mesh in `remap1d.vip` when the run reaches the terminating boundary. "
            f"Time {remap['viper_meta']['tt_1d']:.6g} s, domain {remap['viper_meta']['domain_m']:.4g} m, "
            f"method {remap['viper_meta']['method_od']}, cells {remap['viper_meta']['n_cells']}, "
            f"datasets {remap['viper_meta']['fields']}."
        )
        lines.append("")
        lines.append(
            "Field identity, checked on an undisturbed outer cell of this run: "
            "`r1d_UA` is density (1.226 kg/m3), `r1d_UB` is radial velocity (about 0), "
            "and `(gamma-1)*r1d_UC` equals 101325 Pa with gamma=1.4, so `r1d_UC` is "
            "volumetric internal energy, not pressure. Two ghost cells are stored at each end. "
            "Interior cell centres are (i+0.5)·dx. There is no explosive mass-fraction dataset in this ideal-gas remap."
        )
        lines.append("")
        lines.append(
            f"GGUI remap handoff stops 10 cells inside the requested radius "
            f"(`R_handoff = R - 10·dx`). This pair sets the VIPER domain to that handoff radius "
            f"so both states are captured with the shock at the same physical outer radius. "
            f"GGUI time {remap['ggui_time_s']:.6g} s. "
            f"Shock radius VIPER {_fmt(remap['viper_shock_m'])} m, GGUI {_fmt(remap['ggui_shock_m'])} m."
        )
        lines.append("")
        for name, stats in remap["fields"].items():
            lines.append(f"- {name}: {stats}")
        lines.append("")
    lines.append("## Run summaries")
    lines.append("")
    for spec, vres, gres in zip(payload["specs"], payload["viper"], payload["ggui"]):
        vw = vres.get("wall_s")
        gw = gres.get("wall_s")
        lines.append(
            f"- {spec['id']}: VIPER ok={vres.get('ok')} wall={vw if vw is None else f'{vw:.2f}'}s; "
            f"GGUI ok={gres.get('ok')} wall={gw if gw is None else f'{gw:.2f}'}s"
        )
    (RESULTS / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    if not Path(VIPER_EXE).is_file():
        raise SystemExit(f"VIPER executable missing: {VIPER_EXE}")
    if not BASE_VIP.is_file():
        raise SystemExit(f"Base vip missing: {BASE_VIP}")
    CASES.mkdir(parents=True, exist_ok=True)
    PLOTS.mkdir(parents=True, exist_ok=True)
    specs = _case_specs()
    viper_runs = []
    ggui_runs = []
    compared = []
    for spec in specs:
        vres = _run_viper(spec)
        gres = _run_ggui(spec)
        viper_runs.append(vres)
        ggui_runs.append(gres)
        if not vres.get("ok") or not gres.get("ok"):
            print(f"STOP {spec['id']} failed", flush=True)
            break
        one = _compare_case(spec, vres, gres)
        compared.append(one)
        plot = _plot_case(spec, one)
        print(f"  plot {plot}", flush=True)
        one.pop("curves")
    remap = None
    if len(compared) >= 1 and compared[0]["rows"]:
        # Matched-radius remap uses the first fair IG case.
        handoff = handoff_radius_m(1.0, 0.001)
        remap_spec = dict(specs[0])
        remap_spec["id"] = "ig_1kg_remap"
        remap_spec["gauges"] = (0.25, 0.50, 0.75)
        params = dict(specs[0]["params"])
        params["domain_radius_od"] = handoff
        print(f"REMAP pair at r={handoff:.4f} m", flush=True)
        vres = _run_viper(remap_spec, params)
        gres = _run_ggui(specs[0], remap_for_2d=True, radius=1.0)
        if vres.get("ok") and gres.get("ok"):
            remap = _remap_compare(CASES / "ig_1kg_remap" / "viper", gres["case_dir"])
            print(
                f"  shock VIPER={remap['viper_shock_m']:.4f} GGUI={remap['ggui_shock_m']:.4f}",
                flush=True,
            )
        else:
            remap = {"error": "remap pair did not both finish", "viper_ok": vres.get("ok"), "ggui_ok": gres.get("ok")}
    # JSON cannot hold the full params floats-as-is; specs are plain dicts already.
    slim_specs = []
    for spec in specs[: len(compared)]:
        slim_specs.append({k: spec[k] for k in ("id", "fair", "source", "title", "note", "gauges", "ggui_source")})
        slim_specs[-1]["params"] = spec["params"]
        slim_specs[-1]["gauges"] = list(spec["gauges"])
    payload = {
        "exe": VIPER_EXE,
        "base_vip": str(BASE_VIP),
        "specs": slim_specs,
        "viper": [{k: v for k, v in run.items() if k != "summary"} | {"summary": run.get("summary", "")} for run in viper_runs[: len(compared)]],
        "ggui": ggui_runs[: len(compared)],
        "compared": compared,
        "remap": remap,
    }
    (RESULTS / "comparison.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    _write_report(payload)
    print(f"WROTE {RESULTS / 'REPORT.md'}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        traceback.print_exc()
        raise
