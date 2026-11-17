"""Smoke: 2D mapped radius comes from the linked 1D R_remap, then a short remap run."""
from __future__ import annotations

import os
import sys
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt5.QtWidgets import QApplication

from axisymmetric_2d import FIXED_MESH, REMAP_SOURCE, validate_case_inputs_2d
from models_2d import ProbePoint2D
from remap_snapshot_1d import declared_remap_radius_m
from tab_2d import Tab2D
from viper_compare.ggui_run import generate_case, run_allrun_with_optional_watchdog

SOURCE = (
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work"
    r"\Case_1D_20261002_230745_d4254e20"
)


def main() -> int:
    declared = declared_remap_radius_m(SOURCE)
    print("declared_R_remap", declared, flush=True)
    if declared != 1.0:
        print("FAIL expected R_remap 1.0", flush=True)
        return 1
    app = QApplication.instance() or QApplication([])
    tab = Tab2D()
    tab.cmb_source.setCurrentText(REMAP_SOURCE)
    tab.set_case_inputs(
        {
            "initialization_source": REMAP_SOURCE,
            "mesh_mode": FIXED_MESH,
            "radius": 1.2,
            "height": 1.2,
            "cell_size": 0.05,
            "end_time_s": 2.0e-5,
            "mapping": {
                "case_path": SOURCE,
                "time_mode": "latest",
                "mapped_radius": 0.25,
            },
        }
    )
    app.processEvents()
    inputs = tab.get_case_inputs()
    print("gui_mapped_radius", inputs.mapping.mapped_radius, flush=True)
    print("status", tab.lbl_remap_status.text(), flush=True)
    if abs(inputs.mapping.mapped_radius - 1.0) > 1e-9:
        print("FAIL GUI did not use R_remap", flush=True)
        return 1
    if abs(inputs.mapping.mapped_radius - 0.99) < 1e-6:
        print("FAIL GUI used the handoff radius", flush=True)
        return 1
    inputs = replace(
        inputs,
        mesh_mode=FIXED_MESH,
        radius=1.2,
        height=1.2,
        cell_size=0.05,
        end_time_s=2.0e-5,
        cores=1,
        probes=(ProbePoint2D("G", 0.4, 0.6),),
        height_of_burst=0.6,
    )
    errors = validate_case_inputs_2d(inputs).errors
    print("validation", errors, flush=True)
    if errors:
        return 1
    generated = generate_case(prefix="MapRadSmoke", inputs=inputs)
    case_dir = generated["case_dir"]
    driver = Path(case_dir) / "remap_2d.py"
    text = driver.read_text(encoding="utf-8")
    print("driver", text, flush=True)
    if "mapped_radius=1" not in text.replace(" ", ""):
        print("FAIL driver radius", flush=True)
        return 1
    if "mapped_radius=0.99" in text.replace(" ", "") or "mapped_radius=0.25" in text.replace(" ", ""):
        print("FAIL driver used handoff or the old saved value", flush=True)
        return 1
    log_dir = str(ROOT / "validation" / "mapped_radius_smoke")
    ran = run_allrun_with_optional_watchdog(
        case_dir=case_dir,
        log_dir=log_dir,
        prefix="maprad",
        watchdog=False,
    )
    print("run", {k: ran[k] for k in ("returncode", "wall_s", "crashed", "case_dir")}, flush=True)
    log = Path(case_dir) / "log.blastFoam"
    ok = log.is_file() and "FOAM FATAL" not in log.read_text(encoding="utf-8", errors="replace")[-2000:]
    print("solver_log", log.is_file(), "fatal_free", ok, flush=True)
    return 0 if ran["returncode"] == 0 and ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
