"""Recapture an existing 1D handoff and run a short 2D remap."""
import json
import sys
from pathlib import Path

ROOT = Path(r"C:\Users\migun\Desktop\GGUI")
sys.path.insert(0, str(ROOT))

from remap_snapshot_1d import positive_source_model, capture_arrays_from_time_dir

cases = {
    "IG": Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg_IG_RK2SSP_20261003_154911"),
    "JWL": Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg_JWL_RK2SSP_20261003_154945"),
}
for name, case in cases.items():
    comp = case / "ggui_1d_run_completion.json"
    data = json.loads(comp.read_text(encoding="utf-8")) if comp.is_file() else {}
    phase = (case / "constant" / "phaseProperties").read_text(encoding="utf-8", errors="replace")
    print(name, "model_field", data.get("source_model"), "identified", positive_source_model(str(case)))
    print("  phases", "phases" in phase, "JWL", "JWL" in phase, "idealGas", "idealGas" in phase)
    times = [p.name for p in case.iterdir() if p.is_dir() and p.name[:1].isdigit()]
    print("  times", times)
    if times:
        label = sorted(times, key=float)[-1]
        captured = capture_arrays_from_time_dir(str(case), label)
        print("  capture", None if captured is None else sorted(captured))
