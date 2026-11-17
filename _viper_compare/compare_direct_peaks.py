"""Compare named-gauge peaks: original direct 2D vs pipefail regeneration."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from viper_compare.extract import load_ggui_probe, peak_overpressure

P_ATM = 101325.0
OLD = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_viperDirect_20260904_223645"
NEW = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_viperDirect_20260905_012343"
OUT = r"C:\VIPER_COMPARE\20260904_222616\ggui\2d_direct_regression\peak_compare.json"


def rows(case: str):
    locs, times, arr = load_ggui_probe(case, "2d", "p")
    out = []
    for i, loc in enumerate(locs):
        r = float(str(loc).split()[0])
        peak, tpeak = peak_overpressure(times, arr[:, i], P_ATM)
        out.append(
            {
                "r_m": r,
                "n": int(times.size),
                "t_end": float(times[-1]) if times.size else None,
                "peak_over_pa": peak,
                "t_peak_s": tpeak,
            }
        )
    return out


def main() -> int:
    old = rows(OLD)
    new = rows(NEW)
    cmp = []
    for a, b in zip(old, new):
        denom = a["peak_over_pa"] or 1.0
        cmp.append(
            {
                "r_m": a["r_m"],
                "old": a["peak_over_pa"],
                "new": b["peak_over_pa"],
                "pct": 100.0 * (b["peak_over_pa"] - a["peak_over_pa"]) / denom,
            }
        )
    payload = {"original": old, "regression": new, "peak_pct_change": cmp}
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
