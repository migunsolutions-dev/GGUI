"""Compare the selected pressureBased JWL run with the existing VIPER TNT case."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "validation" / "viper_1d"))

from viper_compare.extract import as_overpressure
import run_compare as rc

P_ATM = 101325.0
GAUGES = (0.25, 0.50, 0.75)
CASE = Path(
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work"
    r"\JwlActBase_20261003_143646_pressureBased"
)
VIPER = ROOT / "validation" / "viper_1d" / "cases" / "jwl_tnt_r1" / "viper" / "viper1d_th_overpressure.txt"
OUT = Path(__file__).resolve().parent / "results"


def main() -> int:
    _labels, vt, vv = rc.parse_viper_th(str(VIPER))
    radii, gt, gv = rc._read_ggui_gauge(str(CASE), "p")
    rows = []
    fig, axes = plt.subplots(len(GAUGES), 1, figsize=(8.4, 7.2), sharex=False)
    for ax, radius, i in zip(axes, GAUGES, range(len(GAUGES))):
        v_series = vv[:, i]
        g_idx = int(np.argmin(np.abs(np.asarray(radii) - radius)))
        g_series = gv[:, g_idx]
        vm = rc._series_metrics(vt, v_series, P_ATM)
        gm = rc._series_metrics(gt, g_series, P_ATM)
        rows.append(
            {
                "radius_m": radius,
                "blastfoam": gm,
                "viper": vm,
                "pct_arrival": rc._pct(gm["arrival_s"], vm["arrival_s"]),
                "pct_peak": rc._pct(gm["peak_pa"], vm["peak_pa"]),
                "pct_impulse": rc._pct(gm["impulse_pas"], vm["impulse_pas"]),
            }
        )
        ax.plot(np.asarray(vt) * 1e3, as_overpressure(v_series, P_ATM) / 1e6, label="VIPER JWLAB", color="#833c0c")
        ax.plot(np.asarray(gt) * 1e3, as_overpressure(g_series, P_ATM) / 1e6, label="blastFoam pressureBased", color="#1f4e79")
        ax.set_title(f"Gauge {radius:.2f} m")
        ax.set_ylabel("Overpressure (MPa)")
        ax.grid(True, alpha=0.3)
        ax.legend(frameon=False)
    axes[-1].set_xlabel("Time (ms)")
    fig.tight_layout()
    fig.savefig(OUT / "viper_pressureBased.png", dpi=140)
    plt.close(fig)
    (OUT / "viper_pressureBased.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(json.dumps(rows, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
