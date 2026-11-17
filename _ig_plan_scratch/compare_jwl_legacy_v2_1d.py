"""Compare the isolated Legacy-vs-V2 1D JWL pair. Validation only; no retune."""

from __future__ import annotations

import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import jwl_activation_energy as jae
from probe_sampling import arrival_time, first_zero_crossing, positive_impulse
from validation.probes import latest_probe_field_file, parse_probe_history

PAIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jwl_v2_1d_acceptance")
P_ATM = 101325.0
GAUGES = (0.08, 0.12, 0.16, 0.22)


def _xyz_radius(loc: str) -> float:
    parts = [float(p) for p in loc.replace(",", " ").split() if p]
    if len(parts) < 3:
        return float("nan")
    return math.sqrt(parts[0] ** 2 + parts[1] ** 2 + parts[2] ** 2)


def _log_summary(case_dir: str) -> dict:
    path = os.path.join(case_dir, "log.blastFoam")
    out = {
        "exists": os.path.isfile(path),
        "exit_ok": False,
        "final_time": None,
        "max_p": None,
        "min_p": None,
        "min_T": None,
        "fatal": [],
        "negative": [],
        "thermo": None,
        "flux": None,
    }
    if not out["exists"]:
        return out
    text = open(path, encoding="utf-8", errors="replace").read()
    out["exit_ok"] = "End" in text.splitlines()[-40:] or bool(
        re.search(r"^End\s*$", text, flags=re.MULTILINE)
    )
    times = [float(m.group(1)) for m in re.finditer(r"^Time\s*=\s*([0-9eE+.\-]+)", text, re.M)]
    if times:
        out["final_time"] = times[-1]
    max_p = re.findall(r"max\(p\):\s*([0-9eE+.\-]+)", text)
    min_p = re.findall(r"min\(p\):\s*([0-9eE+.\-]+)", text)
    min_t = re.findall(r"min\(T\):\s*([0-9eE+.\-]+)", text)
    if max_p:
        out["max_p"] = float(max_p[-1])
    if min_p:
        out["min_p"] = float(min_p[-1])
    if min_t:
        out["min_T"] = float(min_t[-1])
    out["fatal"] = re.findall(r".*FOAM FATAL.*", text)[:8]
    out["negative"] = [
        line
        for line in re.findall(r".*(?:Negative temperature|Negative pressure).*", text)
    ][:8]
    thermo = re.search(r"Selecting thermodynamics[^\n]*", text)
    flux = re.search(r"Selecting flux[^\n]*", text)
    if thermo:
        out["thermo"] = thermo.group(0)
    if flux:
        out["flux"] = flux.group(0)
    wall = os.path.join(case_dir, "log.walltime")
    if os.path.isfile(wall):
        raw = open(wall, encoding="utf-8", errors="replace").read().strip()
        out["walltime_raw"] = raw
        match = re.search(r"ELAPSED_SEC\s+([0-9eE+.\-]+)", raw)
        if match:
            out["elapsed_s"] = float(match.group(1))
    return out


def _gauge_metrics(case_dir: str) -> list:
    path = latest_probe_field_file(case_dir, "gauges1d", "p")
    if not path:
        path = os.path.join(case_dir, "postProcessing", "gauges1d", "0", "p")
    if not os.path.isfile(path):
        return []
    locations, times, columns = parse_probe_history(path)
    rows = []
    for i, loc in enumerate(locations):
        if i >= len(columns):
            break
        p = [float(v) for v in columns[i]]
        over = [v - P_ATM for v in p]
        r = _xyz_radius(loc)
        peak_i = max(range(len(over)), key=lambda k: over[k]) if over else None
        row = {
            "r_m": r,
            "location": loc,
            "Pmax_Pa": None if peak_i is None else p[peak_i],
            "over_Pmax_Pa": None if peak_i is None else over[peak_i],
            "t_Pmax_s": None if peak_i is None else times[peak_i],
            "t_arrival_s": None,
            "t_plus_s": None,
            "I_plus_Pa_s": None,
        }
        try:
            row["t_arrival_s"] = arrival_time(times, over)
        except ValueError:
            pass
        try:
            t_arr = row["t_arrival_s"]
            if t_arr is None:
                raise ValueError("no arrival")
            t_zero = first_zero_crossing(times, over)
            row["t_plus_s"] = t_zero - t_arr
            row["I_plus_Pa_s"] = positive_impulse(times, over, t_arrival=t_arr, t_zero=t_zero)
        except ValueError:
            if row["t_arrival_s"] is not None and times:
                row["I_plus_incomplete_Pa_s"] = positive_impulse(
                    times, over, t_arrival=row["t_arrival_s"], t_zero=times[-1]
                )
        rows.append(row)
    return rows


def _nearest(rows: list, target: float):
    if not rows:
        return None
    return min(rows, key=lambda row: abs(float(row["r_m"]) - target))


def _ratio(a, b):
    if a is None or b is None or b == 0:
        return None
    return float(a) / float(b)


def main() -> dict:
    setup_path = os.path.join(PAIR, "pair_setup.json")
    setup = json.load(open(setup_path, encoding="utf-8")) if os.path.isfile(setup_path) else {}
    v2 = setup.get("v2_case") or os.path.join(PAIR, "tnt_1kg_jwl_v2")
    legacy = setup.get("legacy_case") or os.path.join(PAIR, "tnt_1kg_jwl_legacy")
    report = {
        "purpose": (
            "Consequence of the JWL E0 unit fix. Reference comparisons are "
            "validation only. No physical parameter may be changed from this."
        ),
        "v2_schema": jae.read_jwl_energy_schema(v2),
        "legacy_schema": jae.read_jwl_energy_schema(legacy),
        "v2": {
            "case": v2,
            "log": _log_summary(v2),
            "gauges": _gauge_metrics(v2),
        },
        "legacy": {
            "case": legacy,
            "log": _log_summary(legacy),
            "gauges": _gauge_metrics(legacy),
        },
        "pairs": [],
    }
    for r in GAUGES:
        a = _nearest(report["v2"]["gauges"], r)
        b = _nearest(report["legacy"]["gauges"], r)
        report["pairs"].append(
            {
                "r_m": r,
                "v2": a,
                "legacy": b,
                "over_Pmax_ratio_v2_over_legacy": _ratio(
                    None if a is None else a.get("over_Pmax_Pa"),
                    None if b is None else b.get("over_Pmax_Pa"),
                ),
                "I_plus_ratio_v2_over_legacy": _ratio(
                    None if a is None else a.get("I_plus_Pa_s"),
                    None if b is None else b.get("I_plus_Pa_s"),
                ),
            }
        )
    out_path = os.path.join(PAIR, "legacy_vs_v2_report.json")
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    print(json.dumps(report, indent=2))
    print(f"wrote {out_path}")
    return report


if __name__ == "__main__":
    main()
