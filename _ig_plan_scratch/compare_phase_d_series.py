"""Phase D series summary. Validation only; do not retune physics."""

from __future__ import annotations

import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from probe_sampling import arrival_time, first_zero_crossing, positive_impulse
from validation.kingery_bulmash import QUANTITY_ARRIVAL, QUANTITY_PEAK_PRESSURE, evaluate
from validation.probes import latest_probe_field_file, parse_probe_history

P_ATM = 101325.0
SERIES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_d", "matrix")


def _xyz_radius(loc: str) -> float:
    parts = [float(p) for p in loc.replace(",", " ").split() if p]
    return math.sqrt(sum(v * v for v in parts[:3]))


def _log(case_dir: str) -> dict:
    path = os.path.join(case_dir, "log.blastFoam")
    out = {"exists": os.path.isfile(path), "exit_ok": False, "final_time": None, "elapsed_s": None}
    if not out["exists"]:
        return out
    text = open(path, encoding="utf-8", errors="replace").read()
    out["exit_ok"] = bool(re.search(r"^End\s*$", text, flags=re.MULTILINE))
    times = [float(m.group(1)) for m in re.finditer(r"^Time\s*=\s*([0-9eE+.\-]+)", text, re.M)]
    if times:
        out["final_time"] = times[-1]
    wall = os.path.join(case_dir, "log.walltime")
    if os.path.isfile(wall):
        match = re.search(r"ELAPSED_SEC\s+([0-9eE+.\-]+)", open(wall, encoding="utf-8").read())
        if match:
            out["elapsed_s"] = float(match.group(1))
    return out


def _gauges(case_dir: str) -> list:
    path = latest_probe_field_file(case_dir, "gauges1d", "p")
    if not path or not os.path.isfile(path):
        return []
    locations, times, columns = parse_probe_history(path)
    rows = []
    for i, loc in enumerate(locations):
        if i >= len(columns):
            break
        p = [float(v) for v in columns[i]]
        over = [v - P_ATM for v in p]
        peak_i = max(range(len(over)), key=lambda k: over[k]) if over else None
        row = {
            "r_m": _xyz_radius(loc),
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
            if row["t_arrival_s"] is not None:
                t_zero = first_zero_crossing(times, over)
                row["t_plus_s"] = t_zero - row["t_arrival_s"]
                row["I_plus_Pa_s"] = positive_impulse(
                    times, over, t_arrival=row["t_arrival_s"], t_zero=t_zero
                )
        except ValueError:
            pass
        try:
            kb_p = evaluate(QUANTITY_PEAK_PRESSURE, range_m=row["r_m"], mass_kg=1.0)
            kb_t = evaluate(QUANTITY_ARRIVAL, range_m=row["r_m"], mass_kg=1.0)
            row["kb_over_Pmax_Pa"] = kb_p.value_si
            row["kb_t_arrival_s"] = kb_t.value_si
            if row["over_Pmax_Pa"] and kb_p.value_si:
                row["over_Pmax_over_kb"] = row["over_Pmax_Pa"] / kb_p.value_si
            if row["t_arrival_s"] and kb_t.value_si:
                row["t_arrival_over_kb"] = row["t_arrival_s"] / kb_t.value_si
        except Exception:
            pass
        rows.append(row)
    return rows


def summarize(series: str) -> dict:
    root = os.path.join(SERIES_DIR, series)
    ig = os.path.join(root, f"tnt_1kg_ig_{series}")
    jwl = os.path.join(root, f"tnt_1kg_jwl_{series}")
    report = {
        "rule": "Reference comparisons are validation only. Do not retune physics.",
        "kb_note": (
            "Kingery-Bulmash/Swisdak overlay is the hemispherical surface-burst "
            "family. These 1D cases are free-air spherical. Overlay only."
        ),
        "series": series,
        "ig": {"case": ig, "log": _log(ig), "gauges": _gauges(ig)},
        "jwl_v2": {"case": jwl, "log": _log(jwl), "gauges": _gauges(jwl)},
    }
    out = os.path.join(root, f"{series}_summary.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    print(json.dumps(report, indent=2))
    print(f"wrote {out}")
    return report


if __name__ == "__main__":
    summarize(sys.argv[1] if len(sys.argv) > 1 else "near")
