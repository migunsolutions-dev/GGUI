"""One method-2 retry from the installed Kingery JWL model, with 3.json applied."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_compare import (  # noqa: E402
    _params,
    _reset_clocks,
    _write_modifier,
)
from viper_compare.vip_gauges import build_model
from viper_compare.viper_run import VIPER_EXE, run_viper

SRC = Path(
    r"C:\Program Files\viperblast_1.31\examples\Example07_Kingery_comparisons_JWLAB\Kingery_comparisons_JWLr01dr01.vip"
)
DEST = Path(__file__).resolve().parent / "cases" / "jwl_method2_clean" / "viper"
DEST.mkdir(parents=True, exist_ok=True)
params = _params("3")
gauges = ((0.25, "G0.25"), (0.50, "G0.50"), (0.75, "G0.75"))
vip = build_model(
    str(SRC),
    str(DEST / "model.vip"),
    gauges_1d=gauges,
    gauges_2d=((0.2, 0.5, "unused2d"),),
    reset_clocks=True,
)
_reset_clocks(Path(vip))
_write_modifier(params, DEST / "mods.json")
print("starting clean method 2", flush=True)
result = run_viper(
    case_dir=str(DEST),
    vip_path=vip,
    json_path=str(DEST / "mods.json"),
    stages=("1d",),
    exe=VIPER_EXE,
    timeout_s=180,
)
print(json.dumps({k: result[k] for k in ("returncode", "wall_s", "th_1d_p_empty", "vprt_bytes")}, indent=2))
th = DEST / "viper1d_th_overpressure.txt"
if th.is_file():
    lines = th.read_text(encoding="utf-8", errors="replace").splitlines()
    print("nlines", len(lines))
    print("first", lines[0] if lines else "")
    print("last", lines[-1] if lines else "")
summary = DEST / "viper_RunSummary.txt"
if summary.is_file():
    print(summary.read_text(encoding="utf-8", errors="replace"))
