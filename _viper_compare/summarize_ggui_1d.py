"""Summarize GGUI 1D viper-match probes vs Kingery-Bulmash at the same radii."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from validation.kingery_bulmash import evaluate
from validation.probes import parse_probe_history

CASE = (
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work"
    r"\Case_1D_viperMatch_20260904_210736"
)
P_ATM = 101325.0
W = 25.0
RADII = (0.50, 0.80, 1.00, 1.20, 1.40, 1.50)


def peak_over_from_column(times, values):
    if not times:
        return None, None
    over = [float(v) - P_ATM for v in values]
    i = max(range(len(over)), key=lambda k: over[k])
    return float(times[i]), float(over[i])


def main() -> None:
    path = os.path.join(CASE, "postProcessing", "probes1d", "0", "p")
    locations, times, columns = parse_probe_history(path) if os.path.isfile(path) else ([], [], [])
    rows = []
    for i, loc in enumerate(locations):
        if i >= len(columns):
            break
        t_pk, ov = peak_over_from_column(times, columns[i])
        rows.append({"loc": loc, "t_peak": t_pk, "over_pa": ov, "source": "probes1d"})

    gpath = os.path.join(CASE, "postProcessing", "gauges1d", "0", "p")
    gauges = []
    if os.path.isfile(gpath):
        gloc, gtimes, gcols = parse_probe_history(gpath)
        for i, r in enumerate((0.50, 0.80, 1.00, 1.20, 1.40)):
            if i >= len(gcols):
                break
            t_pk, ov = peak_over_from_column(gtimes, gcols[i])
            kb = None
            kb_err = None
            try:
                rec = evaluate("peak_incident_overpressure", range_m=r, mass_kg=W)
                kb = rec.value_si
                kb_err = rec.unavailable_reason
            except Exception as exc:
                kb_err = str(exc)
            gauges.append(
                {
                    "r": r,
                    "loc": gloc[i] if i < len(gloc) else "",
                    "t_peak": t_pk,
                    "ggui_over_pa": ov,
                    "kb_over_pa": kb,
                    "ratio": (None if not kb or ov is None else ov / kb),
                    "kb_err": kb_err,
                }
            )

    # log times near VIPER 1D stop (0.000471 s)
    log_path = os.path.join(CASE, "log.blastFoam")
    near = []
    with open(log_path, encoding="utf-8", errors="ignore") as handle:
        last_p = None
        last_t = None
        last_dt = None
        for line in handle:
            if line.startswith("max(p):"):
                last_p = line.strip()
            elif line.startswith("deltaT"):
                last_dt = line.strip()
            elif line.startswith("Time ="):
                last_t = float(line.split("=", 1)[1].strip())
                if 0.0004 <= last_t <= 0.00055:
                    near.append({"t": last_t, "p_line": last_p, "dt_line": last_dt})

    out = {
        "case": CASE,
        "gauges": gauges,
        "n_probes1d_rows": len(rows),
        "viper_1d_stop_t": 0.000471094,
        "ggui_near_viper_t": near[:8],
        "ggui_end_p_line": last_p,
        "ggui_end_t": last_t,
    }
    dest = os.path.join(ROOT, "_viper_compare", "ggui_1d_compare.json")
    with open(dest, "w", encoding="utf-8") as handle:
        json.dump(out, handle, indent=2)
    print(json.dumps(out, indent=2)[:4000])


if __name__ == "__main__":
    main()
