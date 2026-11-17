"""Full Phase D report. Validation only. No calibration."""

from __future__ import annotations

import csv
import json
import math
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from probe_sampling import (
    arrival_time,
    first_zero_crossing,
    impulse_converged,
    positive_impulse,
    samples_in_positive_phase,
)
from remap_handoff_1d import PRIMARY_SHOCK_COMPRESSION_RATIO, primary_shock_arrival_time
from validation.history_quality import assess_history
from validation.kingery_bulmash import QUANTITY_ARRIVAL as KB_ARRIVAL
from validation.kingery_bulmash import QUANTITY_DURATION as KB_DURATION
from validation.kingery_bulmash import QUANTITY_INCIDENT_IMPULSE as KB_IMPULSE
from validation.kingery_bulmash import QUANTITY_PEAK_PRESSURE as KB_PEAK
from validation.kingery_bulmash import evaluate as kb_evaluate
from validation.probes import latest_probe_field_file, parse_probe_history
from validation.ufc_airblast import BURST_SPHERICAL
from validation.ufc_airblast import QUANTITY_ARRIVAL as UFC_ARRIVAL
from validation.ufc_airblast import QUANTITY_DURATION as UFC_DURATION
from validation.ufc_airblast import QUANTITY_INCIDENT_IMPULSE as UFC_IMPULSE
from validation.ufc_airblast import QUANTITY_PEAK_PRESSURE as UFC_PEAK
from validation.ufc_airblast import evaluate as ufc_evaluate
from validation.ufc_waveform import friedlander_overpressure
from validation.ufc_waveform import evaluate as ufc_waveform
from viper_compare.extract import as_overpressure, parse_viper_th

P_ATM = 101325.0
R_CHARGE_1KG = (3.0 * 1.0 / (4.0 * math.pi * 1630.0)) ** (1.0 / 3.0)
BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_d")
OUT = os.path.join(BASE, "PHASE_D_REPORT.json")
MD = os.path.join(BASE, "PHASE_D_REPORT.md")
OVERLAY_DIR = os.path.join(BASE, "overlays")
METRIC_KEYS = ("over_Pmax_Pa", "t_arrival_s", "t_plus_s", "I_plus_Pa_s")


def _rel(a, b):
    if a is None or b is None or b == 0:
        return None
    return (float(a) - float(b)) / float(b)


def _abs(a, b):
    if a is None or b is None:
        return None
    return float(a) - float(b)


def _xyz_r(loc: str) -> float:
    parts = [float(p) for p in loc.replace(",", " ").split() if p]
    return math.sqrt(sum(v * v for v in parts[:3]))


def _scan_log(case_dir: str) -> dict:
    path = os.path.join(case_dir, "log.blastFoam")
    out = {
        "exists": os.path.isfile(path),
        "exit_ok": False,
        "fatal": False,
        "final_time": None,
        "elapsed_s": None,
        "steps": None,
        "dt_min_s": None,
        "dt_median_s": None,
        "dt_t0_s": None,
        "clock_s": None,
    }
    if not out["exists"]:
        return out
    n_times = 0
    last_time = None
    dts = []
    last_clock = None
    fatal = False
    ended = False
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("Time ="):
                try:
                    last_time = float(line.split("=", 1)[1].strip())
                    n_times += 1
                except ValueError:
                    pass
            elif line.startswith("deltaT ="):
                try:
                    dt = float(line.split("=", 1)[1].strip())
                    dts.append(dt)
                    if out["dt_t0_s"] is None:
                        out["dt_t0_s"] = dt
                except ValueError:
                    pass
            elif "ClockTime =" in line:
                match = re.search(r"ClockTime = ([0-9.]+)", line)
                if match:
                    last_clock = float(match.group(1))
            elif "FOAM FATAL" in line:
                fatal = True
            elif line.strip() == "End":
                ended = True
    out["exit_ok"] = ended and not fatal
    out["fatal"] = fatal
    out["final_time"] = last_time
    out["steps"] = n_times
    out["clock_s"] = last_clock
    if dts:
        out["dt_min_s"] = min(dts)
        out["dt_median_s"] = statistics.median(dts)
    wall = os.path.join(case_dir, "log.walltime")
    if os.path.isfile(wall):
        match = re.search(r"ELAPSED_SEC\s+([0-9eE+.\-]+)", open(wall, encoding="utf-8").read())
        if match:
            out["elapsed_s"] = float(match.group(1))
    elif last_clock is not None:
        out["elapsed_s"] = last_clock
    return out


def _metrics_from_pt(times, over, r, mass_kg=1.0, abs_p=None, native_impulse=None, end_time_s=None, reached_end=None):
    row = {
        "r_m": r,
        "Z": r / (mass_kg ** (1.0 / 3.0)) if mass_kg else None,
        "over_Pmax_Pa": None,
        "t_Pmax_s": None,
        "t_arrival_s": None,
        "t_plus_s": None,
        "t_zero_s": None,
        "I_plus_Pa_s": None,
        "I_native_Pa_s": None,
        "I_native_vs_python": None,
        "decay_I_over_Pt": None,
        "samples_in_tplus": None,
        "impulse_converged": None,
        "history_status": None,
        "history_reason": None,
        "shock_arrival_s": None,
    }
    if not times:
        return row
    peak_i = max(range(len(over)), key=lambda k: over[k])
    row["over_Pmax_Pa"] = over[peak_i]
    row["t_Pmax_s"] = times[peak_i]
    try:
        row["t_arrival_s"] = arrival_time(times, over)
    except ValueError:
        pass
    try:
        if row["t_arrival_s"] is not None:
            t0 = first_zero_crossing(times, over)
            row["t_zero_s"] = t0
            row["t_plus_s"] = t0 - row["t_arrival_s"]
            row["I_plus_Pa_s"] = positive_impulse(times, over, t_arrival=row["t_arrival_s"], t_zero=t0)
            row["samples_in_tplus"] = samples_in_positive_phase(times, over)
            ok, _base, _rows = impulse_converged(times, over)
            row["impulse_converged"] = ok
            if row["over_Pmax_Pa"] and row["t_plus_s"]:
                row["decay_I_over_Pt"] = row["I_plus_Pa_s"] / (row["over_Pmax_Pa"] * row["t_plus_s"])
    except ValueError:
        pass
    if native_impulse:
        row["I_native_Pa_s"] = native_impulse[-1] if native_impulse[-1] == native_impulse[-1] else None
        if row["I_plus_Pa_s"] and row["I_native_Pa_s"]:
            row["I_native_vs_python"] = _rel(row["I_native_Pa_s"], row["I_plus_Pa_s"])
    if abs_p:
        row["shock_arrival_s"] = primary_shock_arrival_time(times, abs_p, P_ATM)
    hist = assess_history(
        times,
        [v + P_ATM for v in over] if abs_p is None else abs_p,
        native_impulse,
        p_atm=P_ATM,
        end_time_s=end_time_s,
        reached_end=reached_end,
    )
    row["history_status"] = hist.status
    row["history_reason"] = hist.reason or None
    return row


def _bf_gauges(case_dir: str, mass_kg=1.0, end_time_s=None, reached_end=None) -> list:
    path = latest_probe_field_file(case_dir, "gauges1d", "p")
    if not path or not os.path.isfile(path):
        return []
    locations, times, columns = parse_probe_history(path)
    imp_path = latest_probe_field_file(case_dir, "gauges1d", "impulse")
    imp_cols = []
    if imp_path and os.path.isfile(imp_path):
        _locs, _t, imp_cols = parse_probe_history(imp_path)
    rows = []
    for i, loc in enumerate(locations):
        if i >= len(columns):
            break
        p = [float(v) for v in columns[i]]
        over = [v - P_ATM for v in p]
        native = [float(v) for v in imp_cols[i]] if i < len(imp_cols) else None
        rows.append(
            _metrics_from_pt(
                times,
                over,
                _xyz_r(loc),
                mass_kg,
                abs_p=p,
                native_impulse=native,
                end_time_s=end_time_s,
                reached_end=reached_end,
            )
        )
    return rows


def _shock_front(gauges: list) -> list:
    front = []
    for g in gauges:
        if g.get("t_arrival_s") is None:
            continue
        front.append(
            {
                "r_m": g["r_m"],
                "Z": g.get("Z"),
                "t_arrival_s": g["t_arrival_s"],
                "t_Pmax_s": g.get("t_Pmax_s"),
                "shock_arrival_s": g.get("shock_arrival_s"),
            }
        )
    front.sort(key=lambda row: float(row["r_m"]))
    for i in range(1, len(front)):
        dr = front[i]["r_m"] - front[i - 1]["r_m"]
        dt = front[i]["t_arrival_s"] - front[i - 1]["t_arrival_s"]
        front[i]["U_front_m_s"] = None if dt <= 0 else dr / dt
    return front


def _refs(r, mass_kg=1.0):
    out = {}
    for key, ufc_q, kb_q in (
        ("over_Pmax_Pa", UFC_PEAK, KB_PEAK),
        ("t_arrival_s", UFC_ARRIVAL, KB_ARRIVAL),
        ("t_plus_s", UFC_DURATION, KB_DURATION),
        ("I_plus_Pa_s", UFC_IMPULSE, KB_IMPULSE),
    ):
        u = ufc_evaluate(ufc_q, range_m=r, mass_kg=mass_kg, burst_type=BURST_SPHERICAL)
        k = kb_evaluate(kb_q, range_m=r, mass_kg=mass_kg)
        out[f"ufc_{key}"] = u.value_si
        out[f"kb_{key}"] = k.value_si
        out["ufc_figure"] = u.figure
        out["kb_family"] = "Swisdak 1994 hemispherical surface-burst"
        out["ufc_family"] = "UFC 3-340-02 Fig 2-7 spherical free-air"
    return out


def _audit(case_dir: str) -> dict:
    path = os.path.join(case_dir, "ggui_ig_source_audit.json")
    if not os.path.isfile(path):
        return {}
    return json.load(open(path, encoding="utf-8"))


def _jwl_energy(case_dir: str) -> dict:
    path = os.path.join(case_dir, "ggui_jwl_energy.json")
    if not os.path.isfile(path):
        return {}
    return json.load(open(path, encoding="utf-8"))


def _case(label, path, mass_kg=1.0, extra=None, end_time_s=None, dx=None):
    log = _scan_log(path) if os.path.isdir(path) else {"exists": False}
    rec = {
        "label": label,
        "case": path,
        "log": log,
        "gauges": _bf_gauges(path, mass_kg, end_time_s=end_time_s, reached_end=log.get("exit_ok"))
        if os.path.isdir(path)
        else [],
        "mass_kg": mass_kg,
        "dx_m": dx,
        "cells_across_R_charge": None if dx in (None, 0) else R_CHARGE_1KG * (mass_kg ** (1.0 / 3.0)) / dx,
        "shock_front": [],
        "ig_audit": _audit(path) if os.path.isdir(path) else {},
        "jwl_energy": _jwl_energy(path) if os.path.isdir(path) else {},
    }
    rec["shock_front"] = _shock_front(rec["gauges"])
    if extra:
        rec.update(extra)
    return rec


def _viper_radii(path: str, series_name: str) -> list:
    gauges = {
        "near": (0.10, 0.15, 0.20, 0.30, 0.40, 0.60, 0.80, 1.00),
        "mid": (0.60, 1.00, 1.50, 2.00, 3.00, 4.00, 5.00),
        "far": (2.00, 3.00, 4.00, 5.00, 8.00, 12.00, 16.00, 20.00, 25.00),
    }
    gl = os.path.join(path, "gauge_list.txt")
    radii = []
    if os.path.isfile(gl):
        for line in open(gl, encoding="utf-8"):
            parts = line.split()
            if len(parts) >= 3 and parts[0] == "1d":
                radii.append(float(parts[2]))
    return radii or list(gauges.get(series_name, ()))


def _viper_r_from_label(lab: str, fallback: float) -> float:
    text = str(lab)
    if "=" in text:
        try:
            return float(text.split("=")[-1])
        except ValueError:
            pass
    try:
        return float(text)
    except ValueError:
        return fallback


def _viper_case(name):
    path = os.path.join(BASE, "viper", f"tnt_1kg_viper_ig_{name}")
    th = os.path.join(path, "viper1d_th_overpressure.txt")
    rec = {"label": f"VIPER IG {name}", "case": path, "gauges": [], "method_ok": False, "shock_front": []}
    meta = os.path.join(path, "phase_d_viper.json")
    if os.path.isfile(meta):
        rec["meta"] = json.load(open(meta, encoding="utf-8"))
        rec["method_ok"] = rec["meta"].get("method_od_readback", {}).get("method_od") == 1
    if not os.path.isfile(th):
        return rec
    labels, times, values = parse_viper_th(th)
    radii = _viper_radii(path, name)
    t = [float(x) for x in times]
    for i, lab in enumerate(labels):
        if i >= values.shape[1]:
            break
        col = as_overpressure(values[:, i], P_ATM)
        fallback = radii[i] if i < len(radii) else float("nan")
        r = _viper_r_from_label(lab, fallback)
        rec["gauges"].append(_metrics_from_pt(t, [float(v) for v in col], r, 1.0))
    rec["shock_front"] = _shock_front(rec["gauges"])
    return rec


def _nearest(rows, r):
    if not rows:
        return None
    return min(rows, key=lambda row: abs(float(row["r_m"]) - r))


def _pair_metrics(a, b):
    return {key: {"rel": _rel(None if a is None else a.get(key), None if b is None else b.get(key)),
                  "abs": _abs(None if a is None else a.get(key), None if b is None else b.get(key))}
            for key in METRIC_KEYS}


def _pair_refs(a, refs, prefix):
    return {key: {"rel": _rel(None if a is None else a.get(key), refs.get(f"{prefix}{key}")),
                  "abs": _abs(None if a is None else a.get(key), refs.get(f"{prefix}{key}"))}
            for key in METRIC_KEYS}


def _history(case_dir, fo="gauges1d"):
    path = latest_probe_field_file(case_dir, fo, "p")
    if not path or not os.path.isfile(path):
        return [], [], []
    return parse_probe_history(path)


def _write_overlay_csv(path, rows, fieldnames):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _export_overlays(series, z, ig_case, jwl_case, viper_case):
    ig_locs, ig_t, ig_cols = _history(ig_case) if ig_case and os.path.isdir(ig_case) else ([], [], [])
    jw_locs, jw_t, jw_cols = _history(jwl_case) if jwl_case and os.path.isdir(jwl_case) else ([], [], [])
    viper_th = os.path.join(BASE, "viper", f"tnt_1kg_viper_ig_{series}", "viper1d_th_overpressure.txt")
    v_labs, v_t, v_vals = ([], [], None)
    if os.path.isfile(viper_th):
        v_labs, v_t, v_vals = parse_viper_th(viper_th)
        v_t = [float(x) for x in v_t]

    def col_at(locs, cols, radius):
        if not locs or not cols:
            return None
        idx = min(range(len(locs)), key=lambda i: abs(_xyz_r(locs[i]) - radius))
        if abs(_xyz_r(locs[idx]) - radius) > 0.05 * max(radius, 0.05):
            return None
        return [float(v) - P_ATM for v in cols[idx]]

    ig_over = col_at(ig_locs, ig_cols, z)
    jw_over = col_at(jw_locs, jw_cols, z)
    vp_over = None
    if v_vals is not None and v_labs:
        viper_dir = os.path.join(BASE, "viper", f"tnt_1kg_viper_ig_{series}")
        radii = _viper_radii(viper_dir, series)
        try:
            rs = [_viper_r_from_label(v_labs[i], radii[i] if i < len(radii) else float("nan")) for i in range(len(v_labs))]
            idx = min(range(len(rs)), key=lambda i: abs(float(rs[i]) - z))
            if abs(float(rs[idx]) - z) < 0.05 * max(z, 0.05):
                vp_over = [float(v) for v in as_overpressure(v_vals[:, idx], P_ATM)]
        except (ValueError, IndexError):
            vp_over = None
    wf = ufc_waveform(range_m=z, mass_kg=1.0, burst_type=BURST_SPHERICAL)
    times = []
    for src in (ig_t, jw_t, v_t, list(wf.times_s)):
        times.extend(src)
    times = sorted({float(t) for t in times if t == t})
    if len(times) > 2500:
        step = max(1, len(times) // 2000)
        times = times[::step]

    def interp(src_t, src_y, t):
        if not src_t or not src_y or t < src_t[0] or t > src_t[-1]:
            return None
        lo, hi = 0, len(src_t) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if src_t[mid] <= t:
                lo = mid
            else:
                hi = mid
        if src_t[hi] == src_t[lo]:
            return src_y[lo]
        frac = (t - src_t[lo]) / (src_t[hi] - src_t[lo])
        return src_y[lo] + frac * (src_y[hi] - src_y[lo])

    rows = []
    for t in times:
        ufc_p = None
        if wf.ok:
            ufc_p = friedlander_overpressure(t, wf.peak_pa, wf.arrival_s, wf.duration_s, wf.decay_b)
        rows.append(
            {
                "t_s": t,
                "BF_IG_Pa": None if ig_over is None else interp(ig_t, ig_over, t),
                "BF_JWL_V2_Pa": None if jw_over is None else interp(jw_t, jw_over, t),
                "VIPER_IG_Pa": None if vp_over is None else interp(v_t, vp_over, t),
                "UFC_Friedlander_Pa": ufc_p,
            }
        )
    csv_path = os.path.join(OVERLAY_DIR, f"{series}_Z{z:g}_Pt.csv")
    _write_overlay_csv(csv_path, rows, ["t_s", "BF_IG_Pa", "BF_JWL_V2_Pa", "VIPER_IG_Pa", "UFC_Friedlander_Pa"])
    png_path = os.path.join(OVERLAY_DIR, f"{series}_Z{z:g}_Pt.png")
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(8.5, 4.8))
        for key, label, style in (
            ("BF_IG_Pa", "BF-IG", "-"),
            ("BF_JWL_V2_Pa", "BF-JWL V2", "-"),
            ("VIPER_IG_Pa", "VIPER-IG", "--"),
            ("UFC_Friedlander_Pa", "UFC Fig 2-7 Friedlander", ":"),
        ):
            xs = [row["t_s"] for row in rows if row[key] is not None]
            ys = [row[key] for row in rows if row[key] is not None]
            if xs:
                ax.plot(xs, ys, style, label=label, linewidth=1.3)
        ax.set_xlabel("t [s]")
        ax.set_ylabel("overpressure [Pa]")
        ax.set_title(f"Phase D {series} Z={z:g} m/kg^(1/3)  (validation only)")
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(png_path, dpi=120)
        plt.close(fig)
    except Exception:
        png_path = None
    return {"csv": csv_path, "png": png_path}


def _dx_halving(res_ig, z):
    order = ["4mm", "2mm", "1mm", "0.5mm", "0.25mm"]
    vals = []
    for dx in order:
        rec = res_ig.get(dx)
        if not rec:
            continue
        g = _nearest(rec["gauges"], z)
        if g and g.get("over_Pmax_Pa") is not None:
            vals.append((dx, g["over_Pmax_Pa"]))
    halvings = []
    for i in range(1, len(vals)):
        halvings.append(
            {
                "from": vals[i - 1][0],
                "to": vals[i][0],
                "rel": _rel(vals[i][1], vals[i - 1][1]),
            }
        )
    return halvings


def _hopkinson(mass_block):
    by_z = {}
    for w, payload in mass_block.items():
        for row in payload.get("scaled", []):
            z = row.get("Z")
            if z is None:
                continue
            key = f"{float(z):.3f}"
            by_z.setdefault(key, []).append({"W": float(w), **row})
    collapse = {}
    for key, rows in by_z.items():
        pvals = [r["over_Pmax_Pa"] for r in rows if r.get("over_Pmax_Pa") is not None]
        collapse[key] = {
            "n": len(rows),
            "Pmax_rel_spread": None if len(pvals) < 2 else (max(pvals) - min(pvals)) / max(abs(pvals[-1]), 1.0),
            "rows": rows,
        }
    return collapse


def main() -> dict:
    os.makedirs(OVERLAY_DIR, exist_ok=True)
    report = {
        "title": "Phase D — BF-IG vs BF-JWL V2 vs VIPER-IG vs UFC/KB",
        "rule": (
            "Reference comparisons are validation only. No physical parameter "
            "was changed to improve agreement with UFC, KB, VIPER, IG, legacy "
            "JWL, or any waveform. JWL V2 uses E0 = rho0 * E_charge."
        ),
        "inputs": {
            "W_kg": 1.0,
            "rho_kg_m3": 1630.0,
            "E_charge_J_kg": 4.29e6,
            "p_atm": 101325.0,
            "T_atm": 288.0,
            "maxCo": 0.5,
            "jwl_energy_schema": "JWL_ENERGY_SCHEMA_V2",
            "jwl_E0_Pa": 1630.0 * 4.29e6,
        },
        "matrix": {},
        "pairings": {},
        "resolution": {},
        "mass_scaling": {},
        "runtime": {},
        "overlays": {},
        "failures": [],
        "notes": [],
    }
    matrix = {
        "near": {
            "ig": os.path.join(BASE, "matrix", "near", "tnt_1kg_ig_near"),
            "jwl": os.path.join(BASE, "matrix", "near", "tnt_1kg_jwl_near"),
            "Z": (0.10, 0.15, 0.20, 0.30, 0.40, 0.60, 0.80, 1.00),
            "dx": 0.0005,
            "end_time_s": 1.5e-3,
        },
        "mid": {
            "ig": os.path.join(BASE, "matrix", "mid", "tnt_1kg_ig_mid"),
            "jwl": os.path.join(BASE, "matrix", "mid", "tnt_1kg_jwl_mid"),
            "Z": (0.60, 1.00, 1.50, 2.00, 3.00, 4.00, 5.00),
            "dx": 0.002,
            "end_time_s": 1.5e-2,
        },
        "far": {
            "ig": os.path.join(BASE, "matrix", "far", "tnt_1kg_ig_far"),
            "jwl": os.path.join(BASE, "matrix", "far", "tnt_1kg_jwl_far"),
            "Z": (2.00, 3.00, 4.00, 5.00, 8.00, 12.00, 16.00, 20.00, 25.00),
            "dx": 0.005,
            "end_time_s": 0.1,
        },
    }
    overlay_z = {
        "near": (0.30, 0.60, 1.00),
        "mid": (1.00, 2.00, 5.00),
        "far": (5.00, 12.00, 25.00),
    }
    for name, spec in matrix.items():
        ig = _case(f"BF IG {name}", spec["ig"], end_time_s=spec["end_time_s"], dx=spec["dx"])
        jwl = _case(f"BF JWL V2 {name}", spec["jwl"], end_time_s=spec["end_time_s"], dx=spec["dx"])
        viper = _viper_case(name)
        rows = []
        for z in spec["Z"]:
            a = _nearest(ig["gauges"], z)
            b = _nearest(jwl["gauges"], z)
            c = _nearest(viper["gauges"], z)
            refs = _refs(z, 1.0)
            rows.append(
                {
                    "Z": z,
                    "W_kg": 1.0,
                    "rho_charge": 1630.0,
                    "E_charge": 4.29e6,
                    "dx_m": spec["dx"],
                    "cells_across_R_charge": R_CHARGE_1KG / spec["dx"],
                    "CFL": 0.5,
                    "BF_IG": a,
                    "BF_JWL_V2": b,
                    "VIPER_IG": c,
                    "UFC": {k.replace("ufc_", ""): refs[k] for k in refs if k.startswith("ufc_")},
                    "KB": {k.replace("kb_", ""): refs[k] for k in refs if k.startswith("kb_")},
                    "pairings": {
                        "BF_IG_vs_BF_JWL_V2": _pair_metrics(a, b),
                        "BF_IG_vs_VIPER_IG": _pair_metrics(a, c),
                        "BF_IG_vs_UFC": _pair_refs(a, refs, "ufc_"),
                        "BF_JWL_V2_vs_UFC": _pair_refs(b, refs, "ufc_"),
                        "VIPER_IG_vs_UFC": _pair_refs(c, refs, "ufc_"),
                        "BF_IG_vs_KB": _pair_refs(a, refs, "kb_"),
                        "BF_JWL_V2_vs_KB": _pair_refs(b, refs, "kb_"),
                        "VIPER_IG_vs_KB": _pair_refs(c, refs, "kb_"),
                    },
                }
            )
        report["matrix"][name] = {
            "ig": ig,
            "jwl": jwl,
            "viper": viper,
            "rows": rows,
            "shock_front": {"ig": ig["shock_front"], "jwl": jwl["shock_front"], "viper": viper["shock_front"]},
        }
        report["runtime"][f"BF_IG_{name}"] = {
            "wall_s": ig["log"].get("elapsed_s"),
            "steps": ig["log"].get("steps"),
            "dt_min_s": ig["log"].get("dt_min_s"),
            "dt_median_s": ig["log"].get("dt_median_s"),
            "dt_t0_s": ig["log"].get("dt_t0_s"),
            "exit_ok": ig["log"].get("exit_ok"),
        }
        report["runtime"][f"BF_JWL_V2_{name}"] = {
            "wall_s": jwl["log"].get("elapsed_s"),
            "steps": jwl["log"].get("steps"),
            "dt_min_s": jwl["log"].get("dt_min_s"),
            "dt_median_s": jwl["log"].get("dt_median_s"),
            "dt_t0_s": jwl["log"].get("dt_t0_s"),
            "exit_ok": jwl["log"].get("exit_ok"),
        }
        ig_w = ig["log"].get("elapsed_s")
        jw_w = jwl["log"].get("elapsed_s")
        report["runtime"][f"BF_IG_{name}"]["jwl_over_ig"] = None if not ig_w or not jw_w else jw_w / ig_w
        if viper.get("meta"):
            report["runtime"][f"VIPER_IG_{name}"] = {"wall_s": viper["meta"].get("wall_s"), "method_ok": viper.get("method_ok")}
        if ig["log"].get("exit_ok") and jwl["log"].get("exit_ok"):
            report["overlays"][name] = [_export_overlays(name, z, spec["ig"], spec["jwl"], viper.get("case")) for z in overlay_z[name]]

    res = {"ig": {}, "jwl": {}, "spread": {}, "dx_halving": {}}
    mapping = {
        "ig": {
            "4mm": (os.path.join(BASE, "resolution", "ig", "tnt_1kg_ig_dx4mm"), 0.004),
            "2mm": (os.path.join(BASE, "resolution", "ig", "tnt_1kg_ig_dx2mm"), 0.002),
            "1mm": (os.path.join(BASE, "resolution", "ig", "tnt_1kg_ig_dx1mm"), 0.001),
            "0.5mm": (os.path.join(BASE, "matrix", "near", "tnt_1kg_ig_near"), 0.0005),
            "0.25mm": (os.path.join(BASE, "resolution", "ig", "tnt_1kg_ig_dx0.25mm"), 0.00025),
        },
        "jwl": {
            "2mm": (os.path.join(BASE, "resolution", "jwl", "tnt_1kg_jwl_dx2mm"), 0.002),
            "1mm": (os.path.join(BASE, "resolution", "jwl", "tnt_1kg_jwl_dx1mm"), 0.001),
            "0.5mm": (os.path.join(BASE, "matrix", "near", "tnt_1kg_jwl_near"), 0.0005),
        },
    }
    for model, files in mapping.items():
        for dx, (path, dx_m) in files.items():
            res[model][dx] = _case(f"{model} {dx}", path, end_time_s=1.5e-3, dx=dx_m)
    for z in (0.30, 0.60, 1.00):
        ig_vals = []
        for dx, rec in res["ig"].items():
            g = _nearest(rec["gauges"], z)
            if g and g.get("over_Pmax_Pa") is not None:
                ig_vals.append((dx, g["over_Pmax_Pa"]))
        jwl_fine = _nearest(res["jwl"]["0.5mm"]["gauges"], z)
        ig_fine = _nearest(res["ig"]["0.5mm"]["gauges"], z)
        spread = None
        if len(ig_vals) >= 2:
            nums = [v for _dx, v in ig_vals]
            spread = (max(nums) - min(nums)) / max(abs(nums[-1]), 1.0)
        model_diff = None
        if ig_fine and jwl_fine and ig_fine.get("over_Pmax_Pa") and jwl_fine.get("over_Pmax_Pa"):
            model_diff = abs(ig_fine["over_Pmax_Pa"] - jwl_fine["over_Pmax_Pa"]) / abs(jwl_fine["over_Pmax_Pa"])
        last_half = None
        halves = _dx_halving(res["ig"], z)
        if halves:
            last_half = halves[-1]["rel"]
        res["spread"][str(z)] = {
            "ig_Pmax": {dx: val for dx, val in ig_vals},
            "ig_Pmax_rel_spread": spread,
            "ig_vs_jwl_Pmax_rel": model_diff,
            "last_dx_halving_rel": last_half,
            "model_diff_over_res_spread": None if spread in (None, 0) or model_diff is None else model_diff / spread,
            "model_diff_over_last_halving": None
            if last_half in (None, 0) or model_diff is None
            else model_diff / abs(last_half),
            "dx_halving": halves,
        }
        res["dx_halving"][str(z)] = halves
    report["resolution"] = res

    mass = {"A": {}, "B": {}}
    mass_meta = {
        "A": {0.1: 0.0009283177667225559, 1.0: 0.002, 10.0: 0.004308869380063768},
        "B": {0.1: 0.001, 1.0: 0.001, 10.0: 0.001},
    }
    for series, folder in (("A", "series_a"), ("B", "series_b")):
        for w in (0.1, 1.0, 10.0):
            path = os.path.join(BASE, "mass", folder, f"tnt_{w:g}kg_ig_{series}")
            rec = _case(f"IG {series} {w:g}kg", path, mass_kg=w, dx=mass_meta[series][w], end_time_s=None)
            if rec["log"].get("fatal"):
                report["failures"].append(
                    {
                        "case": path,
                        "series": f"mass {series}",
                        "W_kg": w,
                        "final_time": rec["log"].get("final_time"),
                        "note": (
                            "blastFoam aborted in thermoModel::T after dt collapse. "
                            "Physics were not retuned. Remaining cases continued."
                        ),
                    }
                )
            scaled = []
            w13 = w ** (1.0 / 3.0)
            for g in rec["gauges"]:
                scaled.append(
                    {
                        "Z": g["Z"],
                        "over_Pmax_Pa": g["over_Pmax_Pa"],
                        "t_arrival_scaled": None if g["t_arrival_s"] is None else g["t_arrival_s"] / w13,
                        "t_plus_scaled": None if g["t_plus_s"] is None else g["t_plus_s"] / w13,
                        "I_plus_scaled": None if g["I_plus_Pa_s"] is None else g["I_plus_Pa_s"] / w13,
                    }
                )
            mass[series][str(w)] = {"case": rec, "scaled": scaled}
        usable = {
            key: payload
            for key, payload in mass[series].items()
            if isinstance(payload, dict) and (payload.get("case") or {}).get("log", {}).get("exit_ok")
        }
        mass[series]["hopkinson_collapse"] = _hopkinson(usable)
    report["mass_scaling"] = mass

    overlap = {}
    for z in (0.6, 1.0):
        n = _nearest(report["matrix"]["near"]["ig"]["gauges"], z)
        m = _nearest(report["matrix"]["mid"]["ig"]["gauges"], z)
        overlap[f"near_mid_ig_Z{z}"] = {
            "Pmax_rel": _rel(None if n is None else n.get("over_Pmax_Pa"), None if m is None else m.get("over_Pmax_Pa")),
            "ta_rel": _rel(None if n is None else n.get("t_arrival_s"), None if m is None else m.get("t_arrival_s")),
            "I_rel": _rel(None if n is None else n.get("I_plus_Pa_s"), None if m is None else m.get("I_plus_Pa_s")),
        }
        nj = _nearest(report["matrix"]["near"]["jwl"]["gauges"], z)
        mj = _nearest(report["matrix"]["mid"]["jwl"]["gauges"], z)
        overlap[f"near_mid_jwl_Z{z}"] = {
            "Pmax_rel": _rel(None if nj is None else nj.get("over_Pmax_Pa"), None if mj is None else mj.get("over_Pmax_Pa")),
        }
    for z in (2.0, 5.0):
        m = _nearest(report["matrix"]["mid"]["ig"]["gauges"], z)
        f = _nearest(report["matrix"]["far"]["ig"]["gauges"], z)
        overlap[f"mid_far_ig_Z{z}"] = {
            "Pmax_rel": _rel(None if m is None else m.get("over_Pmax_Pa"), None if f is None else f.get("over_Pmax_Pa")),
            "ta_rel": _rel(None if m is None else m.get("t_arrival_s"), None if f is None else f.get("t_arrival_s")),
            "I_rel": _rel(None if m is None else m.get("I_plus_Pa_s"), None if f is None else f.get("I_plus_Pa_s")),
        }
    report["overlap"] = overlap
    report["notes"].append(
        "KB/Swisdak is hemispherical surface-burst. UFC Fig 2-7 is spherical free-air, "
        "the correct family for these 1D cases. Overlay both; do not merge labels."
    )
    report["notes"].append(
        "Incomplete t+/I+ means the positive phase did not recross zero before endTime. "
        "Those impulse numbers are not used as UFC/KB comparable values."
    )
    report["notes"].append(
        "0.5 mm resolution cases reuse Near (R=1.2 m, same mesh). They were not rerun."
    )
    report["notes"].append(
        "blastFoam native impulse last-sample is not I+: it continues through the "
        "negative phase. Python trapezoidal I+ over [ta, t0] is the comparison quantity."
    )
    report["notes"].append(
        "VIPER Far Z=25 ΔPmax is not a usable peak (domain-edge / incomplete capture). "
        "Do not use that row for Pmax pairing."
    )
    report["notes"].append(
        "Series A W=10 kg is excluded from Hopkinson collapse because the run aborted."
    )
    a10 = os.path.join(BASE, "mass", "series_a", "tnt_10kg_ig_A")
    if os.path.isfile(os.path.join(a10, "FAILURE.txt")):
        report["notes"].append(open(os.path.join(a10, "FAILURE.txt"), encoding="utf-8").read().strip())

    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    _write_md(report)
    print(f"wrote {OUT}")
    print(f"wrote {MD}")
    return report


def _fmt(x, sig=4):
    if x is None:
        return "—"
    if isinstance(x, bool):
        return "yes" if x else "no"
    try:
        return f"{float(x):.{sig}g}"
    except (TypeError, ValueError):
        return "—"


def _rel_cell(pair, key):
    if not pair:
        return "—"
    item = pair.get(key) or {}
    return _fmt(item.get("rel") if isinstance(item, dict) else item)


def _write_md(report: dict) -> None:
    lines = [
        "# Phase D report",
        "",
        report["rule"],
        "",
        "Frozen inputs: TNT `W=1 kg`, `ρ=1630`, `E_charge=4.29e6 J/kg`, `maxCo=0.5`.",
        "JWL V2: `E0 = ρ0 · E_charge = 6.9927e9 Pa`. No parameter was fitted.",
        "UFC = Fig 2-7 spherical free-air. KB/Swisdak = hemispherical overlay only.",
        "",
        "## Runtime",
        "",
        "| Run | wall [s] | steps | dt(t=0) | dt min | dt median | JWL/IG | exit |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for key, val in report["runtime"].items():
        if not isinstance(val, dict):
            lines.append(f"| {key} | {_fmt(val)} | — | — | — | — | — | — |")
            continue
        lines.append(
            "| {k} | {w} | {s} | {t0} | {mn} | {md} | {r} | {ok} |".format(
                k=key,
                w=_fmt(val.get("wall_s")),
                s=_fmt(val.get("steps"), 6),
                t0=_fmt(val.get("dt_t0_s")),
                mn=_fmt(val.get("dt_min_s")),
                md=_fmt(val.get("dt_median_s")),
                r=_fmt(val.get("jwl_over_ig")),
                ok=_fmt(val.get("exit_ok")),
            )
        )
    if report["failures"]:
        lines += ["", "## Failures (not retuned)", ""]
        for fail in report["failures"]:
            lines.append(
                f"- `{fail['case']}` W={fail.get('W_kg')} aborted at t={_fmt(fail.get('final_time'))}. {fail['note']}"
            )
    lines += ["", "## Scaled-distance matrix", ""]
    for name, block in report["matrix"].items():
        lines += [
            f"### {name}",
            "",
            "| Z | BF-IG ΔPmax | BF-JWL V2 | VIPER-IG | UFC 2-7 | KB/Swisdak | IG/JWL | IG/VIPER | IG/UFC | JWL/UFC | VIPER/UFC |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for row in block["rows"]:
            ig = row.get("BF_IG") or {}
            jw = row.get("BF_JWL_V2") or {}
            vp = row.get("VIPER_IG") or {}
            ufc = row.get("UFC") or {}
            kb = row.get("KB") or {}
            p = row["pairings"]
            lines.append(
                "| {Z} | {ig} | {jw} | {vp} | {ufc} | {kb} | {ij} | {iv} | {iu} | {ju} | {vu} |".format(
                    Z=_fmt(row["Z"], 3),
                    ig=_fmt(ig.get("over_Pmax_Pa")),
                    jw=_fmt(jw.get("over_Pmax_Pa")),
                    vp=_fmt(vp.get("over_Pmax_Pa")),
                    ufc=_fmt(ufc.get("over_Pmax_Pa")),
                    kb=_fmt(kb.get("over_Pmax_Pa")),
                    ij=_rel_cell(p["BF_IG_vs_BF_JWL_V2"], "over_Pmax_Pa"),
                    iv=_rel_cell(p["BF_IG_vs_VIPER_IG"], "over_Pmax_Pa"),
                    iu=_rel_cell(p["BF_IG_vs_UFC"], "over_Pmax_Pa"),
                    ju=_rel_cell(p["BF_JWL_V2_vs_UFC"], "over_Pmax_Pa"),
                    vu=_rel_cell(p["VIPER_IG_vs_UFC"], "over_Pmax_Pa"),
                )
            )
        lines += [
            "",
            "Arrival / duration / impulse (relative differences):",
            "",
            "| Z | IG ta/UFC | JWL ta/UFC | VIPER ta/UFC | IG t+/UFC | JWL t+/UFC | IG I+/UFC | JWL I+/UFC | VIPER I+/UFC | IG I+ hist |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for row in block["rows"]:
            p = row["pairings"]
            ig = row.get("BF_IG") or {}
            lines.append(
                "| {Z} | {a} | {b} | {c} | {d} | {e} | {f} | {g} | {h} | {st} |".format(
                    Z=_fmt(row["Z"], 3),
                    a=_rel_cell(p["BF_IG_vs_UFC"], "t_arrival_s"),
                    b=_rel_cell(p["BF_JWL_V2_vs_UFC"], "t_arrival_s"),
                    c=_rel_cell(p["VIPER_IG_vs_UFC"], "t_arrival_s"),
                    d=_rel_cell(p["BF_IG_vs_UFC"], "t_plus_s"),
                    e=_rel_cell(p["BF_JWL_V2_vs_UFC"], "t_plus_s"),
                    f=_rel_cell(p["BF_IG_vs_UFC"], "I_plus_Pa_s"),
                    g=_rel_cell(p["BF_JWL_V2_vs_UFC"], "I_plus_Pa_s"),
                    h=_rel_cell(p["VIPER_IG_vs_UFC"], "I_plus_Pa_s"),
                    st=ig.get("history_status") or "—",
                )
            )
        lines += ["", "Waveform / impulse quality:", "", "| Z | IG I+/(P t+) | JWL I+/(P t+) | VIPER I+/(P t+) | IG samples in t+ | IG I+ conv | IG native/python I+ |", "|---|---|---|---|---|---|---|"]
        for row in block["rows"]:
            ig = row.get("BF_IG") or {}
            jw = row.get("BF_JWL_V2") or {}
            vp = row.get("VIPER_IG") or {}
            lines.append(
                "| {Z} | {a} | {b} | {c} | {d} | {e} | {f} |".format(
                    Z=_fmt(row["Z"], 3),
                    a=_fmt(ig.get("decay_I_over_Pt")),
                    b=_fmt(jw.get("decay_I_over_Pt")),
                    c=_fmt(vp.get("decay_I_over_Pt")),
                    d=_fmt(ig.get("samples_in_tplus"), 6),
                    e=_fmt(ig.get("impulse_converged")),
                    f=_fmt(ig.get("I_native_vs_python")),
                )
            )
        lines += ["", "Shock-front passage (gauge arrival):", "", "| r [m] | IG ta | JWL ta | VIPER ta | IG U_front | JWL U_front |", "|---|---|---|---|---|---|"]
        front_ig = {round(x["r_m"], 6): x for x in block.get("shock_front", {}).get("ig", [])}
        front_jw = {round(x["r_m"], 6): x for x in block.get("shock_front", {}).get("jwl", [])}
        front_vp = {round(x["r_m"], 6): x for x in block.get("shock_front", {}).get("viper", [])}
        radii = sorted(set(front_ig) | set(front_jw) | set(front_vp))
        for r in radii:
            igf = front_ig.get(r) or {}
            jwf = front_jw.get(r) or {}
            vpf = front_vp.get(r) or {}
            lines.append(
                f"| {_fmt(r)} | {_fmt(igf.get('t_arrival_s'))} | {_fmt(jwf.get('t_arrival_s'))} | {_fmt(vpf.get('t_arrival_s'))} | {_fmt(igf.get('U_front_m_s'))} | {_fmt(jwf.get('U_front_m_s'))} |"
            )
        lines.append("")
    lines += [
        "## Resolution spread vs source-model difference",
        "",
        "Near-domain gauges. 0.5 mm reused from Near. Statement: IG-vs-JWL difference relative to the IG dx-halving change.",
        "",
        "| Z | IG Pmax 4→0.25 spread | last dx-halving | IG vs JWL V2 | (model)/(spread) | (model)/(last half) |",
        "|---|---|---|---|---|---|",
    ]
    for z, item in report["resolution"].get("spread", {}).items():
        lines.append(
            f"| {z} | {_fmt(item.get('ig_Pmax_rel_spread'))} | {_fmt(item.get('last_dx_halving_rel'))} | {_fmt(item.get('ig_vs_jwl_Pmax_rel'))} | {_fmt(item.get('model_diff_over_res_spread'))} | {_fmt(item.get('model_diff_over_last_halving'))} |"
        )
    lines += ["", "IG Pmax vs dx:", "", "| Z | 4 mm | 2 mm | 1 mm | 0.5 mm | 0.25 mm |", "|---|---|---|---|---|---|"]
    for z, item in report["resolution"].get("spread", {}).items():
        p = item.get("ig_Pmax") or {}
        lines.append(
            f"| {z} | {_fmt(p.get('4mm'))} | {_fmt(p.get('2mm'))} | {_fmt(p.get('1mm'))} | {_fmt(p.get('0.5mm'))} | {_fmt(p.get('0.25mm'))} |"
        )
    lines += ["", "## Hopkinson mass scaling", ""]
    for series in ("A", "B"):
        lines += [f"### Series {series}", "", "| W | Z | Pmax | ta / W^(1/3) | t+ / W^(1/3) | I+ / W^(1/3) | exit |", "|---|---|---|---|---|---|---|"]
        block = report["mass_scaling"].get(series, {})
        for w in ("0.1", "1.0", "10.0"):
            payload = block.get(w) or block.get(w.rstrip("0").rstrip(".")) or {}
            rec = payload.get("case") or {}
            ok = (rec.get("log") or {}).get("exit_ok")
            for row in payload.get("scaled") or []:
                lines.append(
                    f"| {w} | {_fmt(row.get('Z'))} | {_fmt(row.get('over_Pmax_Pa'))} | {_fmt(row.get('t_arrival_scaled'))} | {_fmt(row.get('t_plus_scaled'))} | {_fmt(row.get('I_plus_scaled'))} | {_fmt(ok)} |"
                )
        lines += ["", "Collapse spread in Pmax(Z):", ""]
        for key, item in (block.get("hopkinson_collapse") or {}).items():
            if key == "n":
                continue
            lines.append(f"- Z≈{key}: n={item.get('n')} Pmax rel spread={_fmt(item.get('Pmax_rel_spread'))}")
        lines.append("")
    lines += ["## Overlap (same Z, different series)", ""]
    for key, val in report.get("overlap", {}).items():
        if isinstance(val, dict):
            lines.append(
                f"- `{key}`: Pmax={_fmt(val.get('Pmax_rel'))}  ta={_fmt(val.get('ta_rel'))}  I+={_fmt(val.get('I_rel'))}"
            )
        else:
            lines.append(f"- `{key}`: {_fmt(val)}")
    lines += ["", "## P(t) overlays", ""]
    for name, items in report.get("overlays", {}).items():
        for item in items:
            extra = f"  plot: `{item['png']}`" if item.get("png") else ""
            lines.append(f"- {name}: `{item['csv']}`{extra}")
    lines += ["", "## Notes", ""]
    for note in report["notes"]:
        lines.append(f"- {note}")
    lines.append("")
    with open(MD, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


if __name__ == "__main__":
    main()
