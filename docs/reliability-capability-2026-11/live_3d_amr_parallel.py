"""Live 3D AMR, two cores, balance off, interrupt and resume."""
from __future__ import annotations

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
    print("DIALOG", [str(arg)[:160] for arg in args[:2]])
    return QMessageBox.Ok


def _times(case):
    found = []
    if not case or not os.path.isdir(case):
        return found
    for name in os.listdir(case):
        try:
            value = float(name)
        except ValueError:
            continue
        if value > 0 and os.path.isdir(os.path.join(case, name)):
            found.append(value)
    return sorted(found)


def _wait(app, seconds, until=None):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.05)
    return False


def main() -> int:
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
    tab = window.tab_3d
    window.tabs.setCurrentWidget(tab)
    tab.rad_dyn_mesh.setChecked(True)
    tab.scell.setValue(0.1)
    for widget in (tab.sx1, tab.sy1, tab.sz1):
        widget.setValue(-0.4)
    for widget in (tab.sx2, tab.sy2, tab.sz2):
        widget.setValue(0.4)
    tab.cx.setValue(0.05)
    tab.cy.setValue(0.05)
    tab.cz.setValue(0.05)
    tab.c_mass.setValue(5.0)
    tab.combo_charge_seed_mode.setCurrentText("Off")
    tab.spin_refine_max.setValue(1)
    tab.spin_cores.setValue(2)
    tab.spin_end.setValue(5.0e-4)
    tab.spin_write.setValue(10)
    tab._enable_balancing = False
    for _ in range(8):
        app.processEvents()
    window.on_initialize_model_3d(tab.get_case_inputs())
    _wait(app, 240, lambda: (not window._prep_is_active()) and bool(window.active_case_dir_3d))
    case = window.active_case_dir_3d or ""
    report = {"case": case, "status_after_init": window.status_bar.lbl_status.text()}
    if not case or not os.path.isdir(os.path.join(case, "0")):
        print(report)
        return 1
    dynamic = open(os.path.join(case, "constant", "dynamicMeshDict"), encoding="utf-8").read()
    report["balance_no"] = "balance no;" in dynamic
    report["balance_yes"] = "balance yes;" in dynamic
    report["cores"] = tab.get_case_inputs().cores
    report["amr"] = tab.get_case_inputs().enable_dyn_refine
    window.run_3d_process()
    _wait(app, 30, lambda: window.runner is not None and window.runner.isRunning())
    _wait(app, 8)
    report["running_at_interrupt"] = bool(window.runner is not None and window.runner.isRunning())
    window.on_stop_request()
    _wait(app, 40, lambda: window.runner is None or not window.runner.isRunning())
    report["status_after_interrupt"] = window.status_bar.lbl_status.text()
    report["times_after_interrupt"] = _times(case)
    window.tabs.setCurrentWidget(window.tab_time_history)
    app.processEvents()
    report["history_status"] = window.status_bar.lbl_status.text()
    window.tabs.setCurrentWidget(window.tab_validation)
    app.processEvents()
    report["validation_status"] = window.status_bar.lbl_status.text()
    window.tabs.setCurrentWidget(tab)
    window.grab().save(os.path.join(OUT, "18_3d_amr_interrupt.png"))
    if report["times_after_interrupt"]:
        window.run_3d_process()
        _wait(app, 180, lambda: window.runner is None or not window.runner.isRunning())
        report["status_after_resume"] = window.status_bar.lbl_status.text()
        prepare = ""
        path = os.path.join(case, "log.prepareSolver")
        if os.path.isfile(path):
            prepare = open(path, encoding="utf-8", errors="replace").read()
        report["resume_used_latest"] = "latestTime" in prepare
    log_path = os.path.join(case, "log.blastFoam")
    log = open(log_path, encoding="utf-8", errors="replace").read() if os.path.isfile(log_path) else ""
    report["refined"] = "Refined from" in log
    report["maximum_imbalance"] = "Maximum imbalance" in log
    report["mapping"] = "Mapping the fields" in log
    report["nprocs_2"] = "nProcs : 2" in log
    window.tabs.setCurrentWidget(window.tab_time_history)
    app.processEvents()
    report["history_status_final"] = window.status_bar.lbl_status.text()
    window.grab().save(os.path.join(OUT, "19_3d_amr_resume.png"))
    import json
    print(json.dumps(report, indent=2, default=str))
    ok = (
        report["balance_no"]
        and not report["balance_yes"]
        and report["running_at_interrupt"]
        and report["status_after_interrupt"] == "Interrupted"
        and report.get("resume_used_latest")
        and report["refined"]
        and not report["maximum_imbalance"]
        and report["nprocs_2"]
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
