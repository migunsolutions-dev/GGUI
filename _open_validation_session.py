"""Open GGUI on Validation & Verification with the session cases already run."""
from __future__ import annotations

import json
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "windows"
os.environ["PYTHONUNBUFFERED"] = "1"

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication

from axisymmetric_2d import DIRECT_SOURCE, REMAP_SOURCE
from ggui_logging import configure_logging
from main_new import BlastFoamApp
from qt_bootstrap import prepare_qt_application
from tab_validation import MODE_CONWEP, MODE_HOB, MODE_KB, MODE_NUMERICAL, MODE_REMAP
from validation.session_runs import STATUS_COMPLETED, SessionRun, read_run_metadata

MANIFEST = r"C:\VIPER_COMPARE\GGUI_AUTONOMOUS_AUDIT_20260905_023039\validation_session\manifest.json"
SCREEN_DIR = r"C:\VIPER_COMPARE\GGUI_AUTONOMOUS_AUDIT_20260905_023039\validation_session\screens"
HOB = 0.50
MODES = (
    (MODE_KB, "01_kingery_bulmash", "direct"),
    (MODE_CONWEP, "02_conwep", "direct"),
    (MODE_HOB, "03_hob", "direct"),
    (MODE_REMAP, "04_remap", "remap"),
    (MODE_NUMERICAL, "05_numerical", "direct"),
)


def _session_run(item: dict) -> SessionRun | None:
    case_dir = item.get("case_dir") or ""
    if not case_dir or not os.path.isdir(case_dir):
        return None
    meta = read_run_metadata(case_dir)
    center = meta.get("charge_center") or (
        (0.0, HOB, 0.0) if item.get("dimension") == "2d" else (
            (0.50, 0.50, 0.50) if item.get("dimension") == "3d" else (0.0, 0.0, 0.0)
        )
    )
    if isinstance(center, list):
        center = tuple(float(v) for v in center)
    return SessionRun(
        run_id=str(meta.get("run_id") or item.get("run_id") or "run"),
        sequence=int(meta.get("sequence") or item.get("sequence") or 1),
        dimension=str(meta.get("dimension") or item.get("dimension") or "1d"),
        case_dir=case_dir,
        status=str(meta.get("status") or item.get("status") or STATUS_COMPLETED),
        mass_kg=1.0,
        material_name="TNT",
        p_atm=101325.0,
        hob_m=HOB if item.get("dimension") in ("2d", "3d") else None,
        charge_center=tuple(center),
        domain_radius=item.get("domain_radius") or meta.get("domain_radius"),
        domain_height=item.get("domain_height") or meta.get("domain_height"),
        cell_size=item.get("cell_size") or meta.get("cell_size"),
        end_time_s=item.get("end_time_s") or meta.get("end_time_s"),
        initialization_source=str(
            item.get("initialization_source") or meta.get("initialization_source") or ""
        ),
        source_model="JWL_DETONATION",
        origin_case_dir=case_dir,
    )


def main() -> int:
    with open(MANIFEST, encoding="utf-8") as handle:
        manifest = json.load(handle)
    runs = []
    by_id = {}
    for item in manifest.get("runs") or []:
        run = _session_run(item)
        if run is None:
            print("missing", item.get("case_dir"), flush=True)
            continue
        runs.append(run)
        by_id[run.run_id] = run

    configure_logging()
    app = prepare_qt_application()
    app.setStyle("Fusion")
    window = BlastFoamApp()
    window._session_runs = runs
    remap_2d = by_id.get("2d-remap")
    direct_2d = by_id.get("2d-direct")
    one = by_id.get("1d-remap")
    three = by_id.get("3d-direct")
    window.active_case_initialized_2d = remap_2d is not None
    window.active_case_dir_2d = remap_2d.case_dir if remap_2d else (direct_2d.case_dir if direct_2d else None)
    window.active_case_dir_3d = three.case_dir if three else None
    if one is not None:
        window.tab_2d.set_last_1d_case(one.case_dir)
        window.tab_2d.cmb_source.setCurrentText(REMAP_SOURCE)
        window.tab_2d._set_remap_case_path(one.case_dir, from_last_1d=True)
    window.tab_2d.spin_hob.setValue(HOB)
    window.tab_2d.spin_det_height.setValue(HOB)
    if hasattr(window, "_output_file_options"):
        window._output_file_options.dim2d.keep_openfoam_time_folders = True
        window._output_file_options.dim3d.keep_openfoam_time_folders = True
    hist = getattr(window, "tab_time_history", None)
    if hist is not None:
        hist._run_cases = {
            "1d": one.case_dir if one else "",
            "2d": (direct_2d.case_dir if direct_2d else "") or (remap_2d.case_dir if remap_2d else ""),
            "3d": three.case_dir if three else "",
        }
    def _point_2d(kind: str) -> None:
        if kind == "remap" and remap_2d is not None:
            window.active_case_initialized_2d = True
            window.active_case_dir_2d = remap_2d.case_dir
            window.tab_2d.cmb_source.setCurrentText(REMAP_SOURCE)
            if one is not None:
                window.tab_2d._set_remap_case_path(one.case_dir, from_last_1d=True)
        elif direct_2d is not None:
            window.active_case_initialized_2d = True
            window.active_case_dir_2d = direct_2d.case_dir
            window.tab_2d.cmb_source.setCurrentText(DIRECT_SOURCE)
        window.tab_2d.spin_hob.setValue(HOB)
        window.tab_2d.spin_det_height.setValue(HOB)

    def _grab(stem: str) -> None:
        os.makedirs(SCREEN_DIR, exist_ok=True)
        QApplication.processEvents()
        window.raise_()
        window.activateWindow()
        QApplication.processEvents()
        window.grab().save(os.path.join(SCREEN_DIR, f"{stem}.png"))
        window.tab_validation.grab().save(os.path.join(SCREEN_DIR, f"{stem}_tab.png"))
        print("saved", stem, flush=True)

    def _capture_step(index: int = 0) -> None:
        if index >= len(MODES):
            _point_2d("direct")
            window.tab_validation.combo_mode.setCurrentText(MODE_KB)
            window.tab_validation.refresh_current_run(reset_manual=False)
            window.tabs.setCurrentWidget(window.tab_validation)
            print("Validation screenshots done; leaving Kingery-Bulmash visible.", flush=True)
            return
        mode, stem, kind = MODES[index]
        _point_2d(kind)
        window.tabs.setCurrentWidget(window.tab_validation)
        window.tab_validation.refresh_current_run(reset_manual=False)
        window.tab_validation.combo_mode.setCurrentText(mode)
        if mode == MODE_HOB:
            combo = window.tab_validation.combo_hob_time
            if combo.count() > 1:
                combo.setCurrentIndex(min(4, combo.count() - 1))
        delay_ms = 4500 if mode in (MODE_HOB, MODE_REMAP) else 2500
        QTimer.singleShot(delay_ms, lambda: (_grab(stem), _capture_step(index + 1)))

    window.showMaximized()
    window.tabs.setCurrentWidget(window.tab_validation)
    window.tab_validation.refresh_current_run(reset_manual=True)
    window.tab_validation.refresh_catalog()
    window.raise_()
    window.activateWindow()
    window.setWindowState(window.windowState() | Qt.WindowMaximized)
    print("Validation cases:", [f"{r.dimension}:{r.run_id}:{r.status}" for r in runs], flush=True)
    QTimer.singleShot(1500, _capture_step)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
