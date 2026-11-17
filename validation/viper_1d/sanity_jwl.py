"""Confirm installed method-2 example can run. Does not use 3.json."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_compare import _reset_clocks
from viper_compare.vip_gauges import build_model
from viper_compare.viper_run import VIPER_EXE, run_viper

SRC = Path(
    r"C:\Program Files\viperblast_1.31\examples\Example07_Kingery_comparisons_JWLAB\Kingery_comparisons_JWLr01dr01.vip"
)
DEST = Path(__file__).resolve().parent / "cases" / "jwl_example_sanity" / "viper"
DEST.mkdir(parents=True, exist_ok=True)
vip = build_model(
    str(SRC),
    str(DEST / "model.vip"),
    gauges_1d=((0.10, "G0.10"), (0.20, "G0.20"), (0.30, "G0.30")),
    gauges_2d=((0.2, 0.5, "unused2d"),),
    reset_clocks=True,
)
_reset_clocks(Path(vip))
mods = DEST.parent / "mods.json"
print("sanity method 2", flush=True)
result = run_viper(
    case_dir=str(DEST),
    vip_path=vip,
    json_path=str(mods),
    stages=("1d",),
    exe=VIPER_EXE,
    timeout_s=90,
)
print("return", result["returncode"], "wall", round(result["wall_s"], 2), "empty", result["th_1d_p_empty"])
th = DEST / "viper1d_th_overpressure.txt"
if th.is_file():
    lines = th.read_text(encoding="utf-8", errors="replace").splitlines()
    print("nlines", len(lines))
    print("first", lines[0] if lines else "")
    print("mid", lines[len(lines)//2] if lines else "")
    print("last", lines[-1] if lines else "")
summary = DEST / "viper_RunSummary.txt"
if summary.is_file():
    print(summary.read_text(encoding="utf-8", errors="replace"))
