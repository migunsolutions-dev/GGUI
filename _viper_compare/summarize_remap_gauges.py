"""Summarize remapped 2D gauge P(t). Read-only."""
from __future__ import annotations

import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from validation.probes import VALIDATION_FO, latest_probe_field_file, parse_probe_history
from viper_compare.extract import as_overpressure, load_ggui_probe, peak_overpressure

CASE = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_viperHandoff_20260905_011801"
OUT = r"C:\VIPER_COMPARE\20260904_222616\ggui\1d_to_2d_massfix\gauge_pt.json"
P_ATM = 101325.0
R_REMAP = 0.60


def summarize(locs, times, arr):
    rows = []
    for i, loc in enumerate(locs):
        r = float(str(loc).split()[0])
        p = arr[:, i]
        peak, tpeak = peak_overpressure(times, p, P_ATM)
        rows.append(
            {
                "probe": i,
                "r_m": r,
                "outside_remap": r > R_REMAP,
                "n": int(p.size),
                "p_min": float(np.nanmin(p)),
                "p_max": float(np.nanmax(p)),
                "peak_over_pa": peak,
                "t_peak_s": tpeak,
                "nan": int((~np.isfinite(p)).sum()),
                "left_ambient": bool(np.any(np.abs(p - P_ATM) > 1.0)),
            }
        )
    return rows


def main() -> int:
    locs, times, arr = load_ggui_probe(CASE, "2d", "p")
    val_path = latest_probe_field_file(CASE, VALIDATION_FO["2d"], "p")
    vlocs, vtimes, vcols = parse_probe_history(val_path) if val_path else ([], [], [])
    outside = []
    if vtimes and vcols:
        t = np.asarray(vtimes, dtype=float)
        for loc, col in zip(vlocs, vcols):
            r = float(str(loc).split()[0])
            if r <= R_REMAP:
                continue
            p = np.asarray(col, dtype=float)
            peak, tpeak = peak_overpressure(t, p, P_ATM)
            outside.append(
                {
                    "r_m": r,
                    "p_max": float(np.nanmax(p)),
                    "peak_over_pa": peak,
                    "t_peak_s": tpeak,
                    "n": int(p.size),
                    "left_ambient": bool(np.any(np.abs(p - P_ATM) > 1.0)),
                }
            )
    payload = {
        "case": CASE,
        "n_times_probes2d": int(times.size),
        "t_span": [float(times[0]), float(times[-1])] if times.size else None,
        "named_gauges": summarize(locs, times, arr) if times.size else [],
        "validation_outside_remap_count": len(outside),
        "validation_outside_with_arrival": sum(1 for x in outside if x["peak_over_pa"] > 100),
        "validation_outside_first_last": (outside[:3] + outside[-3:]) if outside else [],
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
