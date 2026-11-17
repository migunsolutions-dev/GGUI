"""VIPER vs GGUI-before vs GGUI-after, same 20 kg / 20 m / 0.005 m IG case."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from viper_compare.extract import (
    arrival_time,
    derived_positive_impulse,
    peak_overpressure,
)
from validation.probes import merged_probe_history

P_ATM = 101325.0
ARRIVAL_PA = 8000.0
GAUGES = (2.0, 5.0, 8.0, 10.0, 15.0, 18.0)
VIPER_METRICS = Path(r"C:\VIPER_COMPARE\20261117_tnt20_20m\viper\saved_ig\metrics.json")
OLD = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\TNT20_IG_20261117_131303"
NEW = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\TNT20_IGfast_20261117_135021"
OUT = Path(r"C:\VIPER_COMPARE\20261117_tnt20_20m\report\compare_before_after.json")

RE_DT = re.compile(r"^deltaT\s*=\s*([0-9.eE+\-]+)")
RE_T = re.compile(r"^Time\s*=\s*([0-9.eE+\-]+)")
RE_CO = re.compile(r"Courant Number Mean/Max =\s*([0-9.eE+\-]+),\s*([0-9.eE+\-]+)")
RE_CLOCK = re.compile(r"ExecutionTime =\s*([0-9.eE+\-]+)\s*s\s+ClockTime =\s*([0-9.eE+\-]+)\s*s")


def log_stats(case: str) -> dict:
    path = Path(case) / "log.blastFoam"
    dts, times, cos, clocks = [], [], [], []
    text = path.read_text(encoding="utf-8", errors="replace")
    rk2 = text.count("RK2SSP: step")
    euler = text.count("Euler: step")
    for line in text.splitlines():
        s = line.strip()
        m = RE_DT.match(s)
        if m:
            dts.append(float(m.group(1)))
            continue
        m = RE_T.match(s)
        if m:
            times.append(float(m.group(1)))
            continue
        m = RE_CO.search(s)
        if m:
            cos.append((float(m.group(1)), float(m.group(2))))
            continue
        m = RE_CLOCK.search(s)
        if m:
            clocks.append((float(m.group(1)), float(m.group(2))))
    t_last = times[-1] if times else None
    clock = clocks[-1][1] if clocks else None
    dt_at = {}
    for target in (0.001, 0.0027, 0.005, 0.006, 0.010):
        best = None
        for t, dt in zip(times, dts[: len(times)]):
            if best is None or abs(t - target) < abs(best[0] - target):
                best = (t, dt)
        if best and t_last is not None and best[0] <= t_last + 1e-12:
            dt_at[str(target)] = {"t": best[0], "dt": best[1]}
    return {
        "t_last": t_last,
        "clock_s": clock,
        "n_steps": len(times),
        "dt_min": min(dts) if dts else None,
        "dt_max": max(dts) if dts else None,
        "dt_last": dts[-1] if dts else None,
        "co_max_last": cos[-1][1] if cos else None,
        "dt_at": dt_at,
        "rk2_mentions": rk2,
        "euler_mentions": euler,
        "physical_per_clock": (t_last / clock) if t_last and clock else None,
        "steps_per_s": (len(times) / clock) if clock else None,
        "complete": t_last is not None and t_last >= 0.040,
    }


def gauge_metrics(case: str) -> list:
    locs, times, cols = merged_probe_history(case, "gauges1d", "p")
    t = np.asarray(times, dtype=float)
    rows = []
    for i, r in enumerate(GAUGES):
        if i >= len(cols) or t.size == 0:
            rows.append({"r_m": r, "status": "missing"})
            continue
        p = np.asarray(cols[i], dtype=float)
        n = min(t.size, p.size)
        if n < 4:
            rows.append({"r_m": r, "status": "too_short", "t_last": float(t[n - 1]) if n else None})
            continue
        tt, pp = t[:n], p[:n]
        peak, tpeak = peak_overpressure(tt, pp, P_ATM)
        ta = arrival_time(tt, pp, P_ATM, ARRIVAL_PA)
        iplus = derived_positive_impulse(tt, pp, P_ATM)
        loc = locs[i] if i < len(locs) else ""
        # Incomplete if the peak is in the last 5% of the trace (still rising / cut off).
        cut = bool(ta is None or tpeak > 0.95 * float(tt[-1]))
        rows.append(
            {
                "r_m": r,
                "loc": loc,
                "ta_s": ta,
                "t_peak_s": tpeak,
                "Pplus_Pa": peak,
                "Iplus_Pas": None if cut else iplus,
                "t_last": float(tt[-1]),
                "incomplete": cut,
            }
        )
    return rows


def pct(a, b):
    if a is None or b is None or b == 0:
        return None
    return 100.0 * (float(a) - float(b)) / float(b)


def main() -> None:
    viper = json.loads(VIPER_METRICS.read_text(encoding="utf-8"))
    old_log = log_stats(OLD)
    new_log = log_stats(NEW)
    old_g = gauge_metrics(OLD)
    new_g = gauge_metrics(NEW)
    vmap = {row["r_m"]: row for row in viper["gauges"]}
    table = []
    for r in GAUGES:
        v = vmap[r]
        o = next((x for x in old_g if x["r_m"] == r), {})
        n = next((x for x in new_g if x["r_m"] == r), {})
        table.append(
            {
                "r_m": r,
                "ta_viper": v["ta_s"],
                "ta_old": o.get("ta_s"),
                "ta_new": n.get("ta_s"),
                "dta_old_pct": pct(o.get("ta_s"), v["ta_s"]),
                "dta_new_pct": pct(n.get("ta_s"), v["ta_s"]),
                "P_viper": v["Pplus_Pa"],
                "P_old": None if o.get("incomplete") else o.get("Pplus_Pa"),
                "P_new": None if n.get("incomplete") else n.get("Pplus_Pa"),
                "dP_old_pct": pct(None if o.get("incomplete") else o.get("Pplus_Pa"), v["Pplus_Pa"]),
                "dP_new_pct": pct(None if n.get("incomplete") else n.get("Pplus_Pa"), v["Pplus_Pa"]),
                "I_viper": v["Iplus_Pas"],
                "I_old": o.get("Iplus_Pas"),
                "I_new": n.get("Iplus_Pas"),
                "old_incomplete": o.get("incomplete"),
                "new_incomplete": n.get("incomplete"),
                "old_t_last": o.get("t_last"),
                "new_t_last": n.get("t_last"),
            }
        )
    payload = {
        "viper": {
            "wall_s": viper["wall_s"],
            "steps": viper["steps"],
            "t_end": viper["tt_end_s"],
            "cells": 4000,
            "dt_end": 1.062e-6,
        },
        "ggui_before": {"case": OLD, **old_log, "cells": 4394},
        "ggui_after": {"case": NEW, **new_log, "cells": 4014},
        "gauges": table,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
