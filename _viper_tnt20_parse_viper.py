"""Snapshot VIPER 1D histories and compute gauge metrics."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from viper_compare.extract import (
    arrival_time,
    derived_positive_impulse,
    parse_viper_th,
    peak_overpressure,
)

SRC = Path(r"C:\VIPER_COMPARE\20261117_tnt20_20m\viper")
DST = SRC / "saved_ig"
GAUGES = (2.0, 5.0, 8.0, 10.0, 15.0, 18.0)
P_ATM = 101325.0
ARRIVAL_PA = 8000.0


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    for name in (
        "viper1d_th_overpressure.txt",
        "viper1d_th_impulse.txt",
        "viper_RunSummary.txt",
        "status_echo.txt",
        "gauge_list.txt",
        "vprt.txt",
        "tnt20_20m_ig_window.json",
    ):
        src = SRC / name
        if src.is_file():
            shutil.copy2(src, DST / name)
    labels, times, p = parse_viper_th(str(DST / "viper1d_th_overpressure.txt"))
    _, _, imp = parse_viper_th(str(DST / "viper1d_th_impulse.txt"))
    rows = []
    n = p.shape[1] if p.size else 0
    for i, r in enumerate(GAUGES[:n]):
        peak, tpeak = peak_overpressure(times, p[:, i], P_ATM)
        ta = arrival_time(times, p[:, i], P_ATM, ARRIVAL_PA)
        iplus = derived_positive_impulse(times, p[:, i], P_ATM)
        native = float(imp[:, i].max()) if imp.size and i < imp.shape[1] else None
        rows.append(
            {
                "r_m": r,
                "ta_s": ta,
                "t_peak_s": tpeak,
                "Pplus_Pa": peak,
                "Iplus_Pas": iplus,
                "native_impulse_max": native,
            }
        )
    payload = {
        "solver": "VIPER",
        "method": 1,
        "wall_s": 26.04,
        "steps": 38854,
        "tt_end_s": float(times[-1]) if times.size else None,
        "n_samples": int(times.size),
        "gauges": rows,
        "labels": labels,
    }
    (DST / "metrics.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
