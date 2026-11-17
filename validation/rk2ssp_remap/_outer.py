"""Print the outer pressure of the four handoff cases."""
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation" / "rarefaction_osc"))
from diagnose_raw import load, times

cases = {
    "IG_Euler": Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg_IG_Euler_20261003_154850"),
    "IG_RK2": Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg_IG_RK2SSP_20261003_154911"),
    "JWL_Euler": Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg_JWL_Euler_20261003_154926"),
    "JWL_RK2": Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg_JWL_RK2SSP_20261003_154945"),
}
for name, case in cases.items():
    avail = [(v, f) for v, f in times(case) if (f / "p").is_file() and v > 0]
    print("\n", name, "times", [v for v, _ in avail])
    data = load(case, avail[-1][1])
    r, p = data["r"], data["p"]
    for target in (0.50, 0.70, 0.90, 0.97, 0.99):
        i = int(np.argmin(np.abs(r - target)))
        print(f"  r={r[i]:.4f} p_kPa={p[i]/1e3:.1f}")
    outer = int(np.where(p > 2 * 101325)[0][-1])
    print(f"  outermost p>2atm r={r[outer]:.4f} p_kPa={p[outer]/1e3:.1f} next={p[min(outer+1, p.size-1)]/1e3:.1f}")
