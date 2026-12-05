"""Open a 3D hemisphere through the existing GGUI controls.

Initialize, Run, Interrupt, and Resume use the buttons and the active-tab
Run entry. The base cell is 0.01 m on a 0.2 m box: 20 by 20 by 20, and the
charge capture has to be hundreds of cells near 1 kg before the solver starts.
The run is stopped after a short early window. It does not change a default
and it does not write into an existing Stage 2 case.
"""
from __future__ import annotations

import faulthandler
import json
import os
import re
import sys
import time

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
OUT = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(OUT, "stage2_hemi3d_gui.json")
PROGRESS = os.path.join(OUT, "stage2_hemi3d_gui_progress.txt")
VERIFY_REPORT = os.path.join(OUT, "stage2_hemi3d_verify.json")
RECORDED_CASE = os.path.join(ROOT, "Case_3D_20261205_111612")


def verify_case(case: str) -> dict:
    """Score a saved hemisphere from its dictionary, init log, and solver log.

    The 3D viewport time is not part of the result. Releasing that view leaves
    the reader times empty even when the written case resumed.
    """
    report = {"case": case, "exists": os.path.isdir(case)}
    if not report["exists"]:
        report["ok"] = False
        return report
    fields_path = os.path.join(case, "system", "setFieldsDict")
    fields = open(fields_path, encoding="utf-8").read() if os.path.isfile(fields_path) else ""
    report["selector"] = "hemisphericalMassToCell" in fields and "normal (0 0 1);" in fields
    report["spherical_selector"] = re.search(r"(?<!hemi)sphericalMassToCell", fields) is not None
    log_text = ""
    for name in ("log.setRefinedFields", "log.initialize"):
        path = os.path.join(case, name)
        if os.path.isfile(path):
            log_text += open(path, encoding="utf-8", errors="replace").read()
    warned = re.search(r"set mass is ([0-9.eE+-]+), ([0-9.eE+-]+)% different", log_text)
    selected = re.search(r"Selected (\d+) cells", log_text)
    volume_line = re.search(r"Set volume of cell: ([0-9.eE+-]+)", log_text)
    if warned:
        report["solver_set_mass_kg"] = float(warned.group(1))
    elif volume_line:
        report["solver_set_volume_m3"] = float(volume_line.group(1))
        report["solver_set_mass_kg"] = 1630.0 * float(volume_line.group(1))
    if selected:
        report["solver_selected_cells"] = int(selected.group(1))
    blast_path = os.path.join(case, "log.blastFoam")
    blast = open(blast_path, encoding="utf-8", errors="replace").read() if os.path.isfile(blast_path) else ""
    report["foam_fatal"] = "FOAM FATAL" in blast
    report["mesh_open_times"] = re.findall(r"Create mesh for time = ([^\n\r]+)", blast)
    opened = []
    for token in report["mesh_open_times"]:
        try:
            opened.append(float(token))
        except ValueError:
            opened.append(None)
    times = []
    for name in os.listdir(case):
        try:
            value = float(name)
        except ValueError:
            continue
        if value > 0 and os.path.isdir(os.path.join(case, name)):
            times.append(value)
    times.sort()
    report["latest_time_s"] = times[-1] if times else None
    report["saved_time_count"] = len(times)
    resumed = False
    if len(opened) >= 2 and opened[0] == 0.0 and opened[1] not in (None, 0.0):
        resumed = any(abs(value - opened[1]) <= 1.0e-12 for value in times)
        if resumed and times:
            resumed = times[-1] > opened[1] + 1.0e-12
    report["resumed_past_saved_time"] = resumed
    cells = report.get("solver_selected_cells")
    mass = report.get("solver_set_mass_kg")
    report["ok"] = bool(
        report["selector"]
        and report["spherical_selector"] is False
        and cells is not None
        and cells >= 200
        and mass is not None
        and abs(mass - 1.0) <= 0.06
        and not report["foam_fatal"]
        and resumed
    )
    return report


def _verify_entry() -> int:
    case = sys.argv[2] if len(sys.argv) > 2 else RECORDED_CASE
    report = verify_case(case)
    with open(VERIFY_REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report.get("ok") else 1


if __name__ == "__main__" and "--verify" in sys.argv:
    raise SystemExit(_verify_entry())

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import QApplication, QMessageBox

from main_new import BlastFoamApp

DIALOGS = []


def _mark(text: str) -> None:
    print(text, flush=True)
    with open(PROGRESS, "a", encoding="utf-8") as handle:
        handle.write(text + "\n")


def _dialog(*args, **_kwargs):
    text = " | ".join(str(arg) for arg in args[:3])
    DIALOGS.append(text[:500])
    print("DIALOG", text[:300], flush=True)
    return QMessageBox.Ok


def _times(case: str):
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


def _poll(seconds, until=None):
    """Wait without entering the Qt event loop. The live 3D viewport aborts there while blastFoam is running."""
    end = time.time() + seconds
    while time.time() < end:
        if until is not None and until():
            return True
        time.sleep(0.2)
    return False


def _save(window, name: str) -> str:
    path = os.path.join(OUT, name)
    window.grab().save(path)
    return path


def main() -> int:
    os.makedirs(ROOT, exist_ok=True)
    faulthandler.enable()
    open(PROGRESS, "w", encoding="utf-8").write("start\n")
    for name in ("information", "warning", "critical", "question", "about"):
        setattr(QMessageBox, name, staticmethod(_dialog))
    app = QApplication.instance() or QApplication(sys.argv)
    _mark("creating window")
    window = BlastFoamApp()
    _mark("window created")
    window.base_projects_path = ROOT
    window.service.base_projects_path = ROOT
    window.resize(1440, 900)
    window.setWindowTitle("GGUI — 3D hemisphere interrupt and resume")
    window.show()
    tab = window.tab_3d
    window.tabs.setCurrentWidget(tab)
    tab.rad_fixed_mesh.setChecked(True)
    tab.c_shape.setCurrentText("Hemisphere")
    tab.c_mat.setCurrentText("TNT")
    tab.c_mass.setValue(1.0)
    tab.c_rho.setValue(1630.0)
    for widget in (tab.sx1, tab.sy1, tab.sz1):
        widget.setValue(0.0)
    for widget in (tab.sx2, tab.sy2, tab.sz2):
        widget.setValue(0.2)
    # 0.01 m is the spacing already measured at 604 charge cells and 0.985 kg.
    # 0.05 m captured 4 cells and is not a usable run.
    tab.scell.setValue(0.01)
    tab.cx.setValue(0.1)
    tab.cy.setValue(0.1)
    tab.cz.setValue(0.0)
    tab.bound_combos["minZ"].setCurrentText("Reflecting")
    tab.combo_charge_seed_mode.setCurrentText("Off")
    tab.spin_cores.setValue(1)
    tab.spin_end.setValue(0.03)
    tab.combo_write_control.setCurrentText("timeStep")
    tab.spin_write.setValue(1)
    for _ in range(10):
        app.processEvents()
    report = {
        "shape": tab.c_shape.currentText(),
        "centre": [tab.cx.value(), tab.cy.value(), tab.cz.value()],
        "minZ": tab.bound_combos["minZ"].currentText(),
        "mesh": tab.rad_fixed_mesh.text() if tab.rad_fixed_mesh.isChecked() else "dynamic",
        "cores": tab.spin_cores.value(),
    }
    _mark("clicking initialize")
    tab.btn_init.click()
    _mark("initialize returned")
    _mark("before idle events")
    app.processEvents()
    _mark("after idle events")
    case = window.active_case_dir_3d or ""
    report["case"] = case
    report["status_after_init"] = window.status_bar.lbl_status.text()
    report["charge_cells_label"] = tab.lbl_result_charge_cells.text()
    report["dialogs_after_init"] = list(DIALOGS)
    fields_path = os.path.join(case, "system", "setFieldsDict")
    if os.path.isfile(fields_path):
        fields = open(fields_path, encoding="utf-8").read()
        report["selector"] = "hemisphericalMassToCell" in fields and "normal (0 0 1);" in fields
        report["spherical_selector"] = "\nsphericalMassToCell" in fields or " sphericalMassToCell" in fields
    log_text = ""
    for name in ("log.setRefinedFields", "log.initialize"):
        path = os.path.join(case, name)
        if os.path.isfile(path):
            log_text += open(path, encoding="utf-8", errors="replace").read()
    report["init_command"] = "setRefinedFields -noRefine" in log_text
    warned = re.search(r"set mass is ([0-9.eE+-]+), ([0-9.eE+-]+)% different", log_text)
    selected = re.search(r"Selected (\d+) cells", log_text)
    volume_line = re.search(r"Set volume of cell: ([0-9.eE+-]+)", log_text)
    if warned:
        report["solver_set_mass_kg"] = float(warned.group(1))
        report["solver_mass_warning_percent"] = float(warned.group(2))
    if volume_line:
        report["solver_set_volume_m3"] = float(volume_line.group(1))
        if "solver_set_mass_kg" not in report:
            report["solver_set_mass_kg"] = 1630.0 * report["solver_set_volume_m3"]
    if selected:
        report["solver_selected_cells"] = int(selected.group(1))
    if report["status_after_init"] != "3D Initialized" or not os.path.isdir(os.path.join(case, "0")):
        _finish(window, report, 1)
        return 1
    charge_cells = report.get("solver_selected_cells")
    charge_mass = report.get("solver_set_mass_kg")
    report["cell_size_m"] = tab.scell.value()
    if (
        charge_cells is None
        or charge_mass is None
        or charge_cells < 200
        or abs(charge_mass - 1.0) > 0.06
    ):
        report["solve_skipped"] = (
            "Initialize did not leave a usable charge. "
            "A short run is not started from a capture of a few cells or a large mass error."
        )
        _dump(report)
        _finish(window, report, 1)
        return 1

    report["screenshot_initialized"] = _save(window, "stage2_hemi3d_initialized.png")
    tab.viewer.set_viewport_active(False)
    _mark("viewport released")
    _mark("before run")
    window.run_active_tab()
    _mark("run returned")
    window.view_timer.stop()
    _mark("timer stopped")
    running = bool(window.runner is not None and window.runner.isRunning())
    _mark(f"runner running {running}")
    started = running or _poll(60, lambda: window.runner is not None and window.runner.isRunning())
    report["solver_started"] = started
    if not started:
        report["status_when_start_failed"] = window.status_bar.lbl_status.text()
        report["dialogs_when_start_failed"] = list(DIALOGS)
        _finish(window, report, 1)
        return 1
    # OpenFOAM ignores a controlDict edit until it is older than fileModificationSkew.
    _poll(14)
    report["still_running_before_interrupt"] = bool(window.runner is not None and window.runner.isRunning())
    report["held_for_skew_s"] = 14
    if report["still_running_before_interrupt"]:
        _mark("interrupting")
        tab.btn_stop.click()
        _poll(45, lambda: window.runner is None or not window.runner.isRunning())
        _mark("interrupt returned")
    report["status_after_interrupt"] = window.status_bar.lbl_status.text()
    report["times_after_interrupt"] = _times(case)
    report["metrics_after_interrupt"] = window.status_bar.lbl_3d_group.text()
    _dump(report)
    tab.viewer.set_viewport_active(True)
    _mark("refresh after interrupt")
    tab.check_mesh_update()
    _wait(app, 3)
    report["viewer_time_after_interrupt"] = getattr(tab.viewer, "_last_refresh_time", None)
    report["viewer_cells_after_interrupt"] = getattr(tab.viewer, "_last_cell_count", None)
    report["screenshot_interrupt"] = _save(window, "stage2_hemi3d_interrupt.png")

    window.run_active_tab()
    window.view_timer.stop()
    _mark("resume returned")
    resumed = _poll(60, lambda: window.runner is not None and window.runner.isRunning())
    report["resume_started"] = resumed
    if resumed:
        before = max(report["times_after_interrupt"] or [0.0])
        _poll(20, lambda: any(value > before + 1.0e-12 for value in _times(case)))
        report["times_during_resume"] = _times(case)
        report["metrics_during_resume"] = window.status_bar.lbl_3d_group.text()
        if window.runner is not None and window.runner.isRunning():
            _poll(14)
            report["resume_still_running_before_second_interrupt"] = True
            _mark("second interrupt")
            tab.btn_stop.click()
            _poll(45, lambda: window.runner is None or not window.runner.isRunning())
            report["second_interrupt_waited"] = True
        report["status_after_resume"] = window.status_bar.lbl_status.text()
        report["times_after_resume"] = _times(case)
        _dump(report)
        tab.viewer.set_viewport_active(True)
        _mark("refresh after resume")
        tab.check_mesh_update()
        _wait(app, 3)
        report["viewer_time_after_resume"] = getattr(tab.viewer, "_last_refresh_time", None)
        report["viewer_cells_after_resume"] = getattr(tab.viewer, "_last_cell_count", None)
        report["screenshot_resume"] = _save(window, "stage2_hemi3d_resume.png")
        _dump(report)
    prepare = ""
    for name in ("log.blastFoam",):
        path = os.path.join(case, name)
        if os.path.isfile(path):
            prepare = open(path, encoding="utf-8", errors="replace").read()
    report["resume_log_has_latest_time"] = "latestTime" in prepare
    report["resume_log_opened_saved_time"] = "Create mesh for time = 0\n" not in prepare.split("Exec   : blastFoam")[-1] if "Exec   : blastFoam" in prepare else False
    starts = re.findall(r"Create mesh for time = ([^\n]+)", prepare)
    report["mesh_open_times"] = starts
    report["dialogs"] = DIALOGS
    later = report.get("times_after_resume") or []
    earlier = report.get("times_after_interrupt") or []
    disk = verify_case(case)
    report["disk_ok"] = disk["ok"]
    report["disk_mesh_open_times"] = disk.get("mesh_open_times")
    # The viewport reader is recorded when it has a time. It is not the pass
    # test: the view is released while blastFoam runs, and that leaves the
    # reader times empty on a case that did resume.
    ok = (
        disk["ok"]
        and report.get("status_after_interrupt") == "Interrupted"
        and bool(earlier)
        and bool(later)
        and max(later) > max(earlier)
    )
    _finish(window, report, 0 if ok else 1)
    return 0 if ok else 1


def _dump(report) -> None:
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)


def _finish(window, report, code: int) -> None:
    report["exit_code"] = code
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    window.close()


if __name__ == "__main__":
    raise SystemExit(main())
