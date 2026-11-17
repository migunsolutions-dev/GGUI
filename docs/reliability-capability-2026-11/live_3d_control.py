"""Live 3D Initialize, Run, Interrupt, Resume on a shown window.

The domain is deliberately small and the mesh is fixed so this checks run
control, not AMR policy.
"""
from __future__ import annotations

import json
import os
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import QApplication, QMessageBox

from main_new import BlastFoamApp

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage1_verify"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live-gui")


def _dialog(*args, **_kwargs):
    print("DIALOG", [str(arg)[:180] for arg in args[:2]])
    return QMessageBox.Ok


def _times(case):
    if not case or not os.path.isdir(case):
        return []
    found = []
    for name in os.listdir(case):
        try:
            value = float(name)
        except ValueError:
            continue
        if value > 0 and os.path.isdir(os.path.join(case, name)):
            found.append(value)
    return sorted(found)


def _wait(app, window, seconds, until=None):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.05)
    return False


def main():
    os.makedirs(ROOT, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    for name in ("information", "warning", "critical", "question", "about"):
        setattr(QMessageBox, name, staticmethod(_dialog))
    app = QApplication.instance() or QApplication([])
    window = BlastFoamApp()
    window.base_projects_path = ROOT
    window.service.base_projects_path = ROOT
    window.resize(1440, 900)
    window.show()
    tab2 = window.tab_2d
    window.tabs.setCurrentWidget(tab2)
    tab2.cmb_source.setCurrentText("Direct Charge")
    tab2.cmb_mesh_mode.setCurrentText("Fixed Mesh")
    tab2.cmb_method.setCurrentText("Ideal-Gas")
    tab2.spin_radius.setValue(0.30)
    tab2.spin_height.setValue(0.40)
    tab2.spin_cell.setValue(0.015)
    tab2.spin_hob.setValue(0.20)
    tab2.spin_mass.setValue(1.0)
    tab2.spin_density.setValue(1630.0)
    tab2.chk_partial.setChecked(True)
    for _ in range(8):
        app.processEvents()
    window.grab().save(os.path.join(OUT, "10_partial_cell_count.png"))
    report = {"partial_charge_cells": tab2.lbl_info_actual.text()}

    tab = window.tab_3d
    window.tabs.setCurrentWidget(tab)
    tab.rad_fixed_mesh.setChecked(True)
    tab.scell.setValue(0.1)
    for widget in (tab.sx1, tab.sy1, tab.sz1):
        widget.setValue(-0.4)
    for widget in (tab.sx2, tab.sy2, tab.sz2):
        widget.setValue(0.4)
    tab.spin_end.setValue(0.02)
    tab.spin_cores.setValue(1)
    tab.spin_write.setValue(5)
    tab.spin_charge_refine.setValue(0)
    for _ in range(8):
        app.processEvents()
    window.on_initialize_model_3d(tab.get_case_inputs())
    _wait(
        app,
        window,
        240,
        lambda: (not window._prep_is_active()) and window.active_case_dir_3d,
    )
    case = window.active_case_dir_3d or ""
    report["case"] = case
    report["status_after_init"] = window.status_bar.lbl_status.text()
    if not case or not os.path.isdir(os.path.join(case, "0")):
        print(json.dumps(report, indent=2))
        return 1
    window.run_3d_process()
    _wait(app, window, 20, lambda: window.runner is not None and window.runner.isRunning())
    _wait(app, window, 4)
    report["running_at_interrupt"] = bool(window.runner is not None and window.runner.isRunning())
    report["times_before_interrupt"] = _times(case)
    window.on_stop_request()
    _wait(app, window, 40, lambda: window.runner is None or not window.runner.isRunning())
    report["status_after_interrupt"] = window.status_bar.lbl_status.text()
    report["times_after_interrupt"] = _times(case)
    window.tabs.setCurrentWidget(window.tab_time_history)
    app.processEvents()
    window.tabs.setCurrentWidget(window.tab_validation)
    app.processEvents()
    window.tabs.setCurrentWidget(tab)
    app.processEvents()
    window.grab().save(os.path.join(OUT, "11_3d_after_interrupt.png"))
    window.run_3d_process()
    _wait(app, window, 90, lambda: window.runner is None or not window.runner.isRunning())
    report["status_after_resume"] = window.status_bar.lbl_status.text()
    report["times_after_resume"] = _times(case)
    prepare = ""
    path = os.path.join(case, "log.prepareSolver")
    if os.path.isfile(path):
        prepare = open(path, encoding="utf-8", errors="replace").read()
    report["resume_used_latest"] = "latestTime" in prepare
    window.tabs.setCurrentWidget(window.tab_time_history)
    app.processEvents()
    report["history_status"] = window.status_bar.lbl_status.text()
    window.tabs.setCurrentWidget(window.tab_validation)
    app.processEvents()
    report["validation_status"] = window.status_bar.lbl_status.text()
    window.grab().save(os.path.join(OUT, "12_3d_after_resume.png"))
    print(json.dumps(report, indent=2))
    return 0 if report["times_after_interrupt"] and report["resume_used_latest"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
