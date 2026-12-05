"""Drive the Run Plan tab on the Stage 2 hemisphere and reopen the saved plan.

Two AMR rows reuse hemi_ivrep_3_a and hemi_ivrep_12_a. One fixed-mesh row is
executed. One AMR row stays pending. The script uses the window's buttons.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton

from dataclasses import asdict

from main_new import BlastFoamApp
from models_2d import CaseInputs2D, ProbePoint2D
from project_io import read_project

OUT = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.join(OUT, "stage2_run_plan.ggui.json")
SHOT = os.path.join(OUT, "stage2_run_plan.png")
REPORT = os.path.join(OUT, "stage2_run_plan_gui.json")
CASE = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2\hemi_ivrep_3_a"
DIALOGS = []


def _dialogs() -> None:
    def record(kind):
        def inner(*args, **kwargs):
            text = ""
            if len(args) >= 3:
                text = str(args[2])
            DIALOGS.append(f"{kind}: {text}")
            print(kind, text, flush=True)
            return QMessageBox.Ok

        return inner

    QMessageBox.critical = record("critical")
    QMessageBox.warning = record("warning")
    QMessageBox.information = record("information")


def _wait(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.05)


def _click(window, label: str) -> None:
    for button in window.tab_run_plan.findChildren(QPushButton):
        if button.text() == label:
            button.click()
            return
    raise RuntimeError(f"button not found: {label}")


def _set(window, row: int, column: int, text: str) -> None:
    item = window.tab_run_plan.table.item(row, column)
    item.setText(text)


def _probes():
    text = open(os.path.join(CASE, "system", "controlDict"), encoding="utf-8").read()
    block = re.search(r"probeLocations\s*\((.*?)\)\s*;", text, re.S).group(1)
    probes = []
    for index, match in enumerate(
        re.finditer(r"\(([0-9eE.+\-]+)[ \t]+([0-9eE.+\-]+)[ \t]+([0-9eE.+\-]+)\)", block)
    ):
        radius = float(match.group(1))
        probes.append(ProbePoint2D(f"G{index + 1}", radius, 0.0))
    return tuple(probes)


def _inputs() -> CaseInputs2D:
    return CaseInputs2D(
        radius=0.2656508757674239,
        height=0.2656508757674239,
        cell_size=0.013282543788371196,
        initialization_source="Direct Charge",
        source_model="JWL_DETONATION",
        charge_shape="Sphere",
        height_of_burst=0.0,
        detonation_height=0.0,
        mass_kg=1.0,
        material_name="TNT",
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        end_time_s=4.0e-5,
        delta_t=1.0e-8,
        write_control_type="adjustableRunTime",
        write_interval_time=1.0e-5,
        mesh_mode="Dynamic Mesh (AMR)",
        charge_seed_mode="Manual",
        charge_refinement_level=4,
        dyn_refine_max=4,
        refine_interval=3,
        unrefine_interval=3,
        n_buffer_layers_dynamic=2,
        lower_refine_threshold=0.1,
        unrefine_threshold=0.1,
        dynamic_max_cells=200000000,
        enable_impulse=True,
        keep_openfoam_time_folders=True,
        probes=_probes(),
        stop_mode="end_time",
    )


def _statuses(window):
    return [
        {"name": row.name, "status": row.status, "case": row.case_dir, "runtime_s": row.runtime_s, "cell": row.cell_size, "mesh": row.mesh_mode, "level": row.max_level, "interval": row.refine_interval}
        for row in window.tab_run_plan.plan.rows
    ]


def _table_text(window):
    table = window.tab_run_plan.results
    headers = [table.horizontalHeaderItem(col).text() for col in range(table.columnCount())]
    rows = []
    for row in range(table.rowCount()):
        rows.append([table.item(row, col).text() if table.item(row, col) else "" for col in range(table.columnCount())])
    return {"headers": headers, "rows": rows}


def main() -> int:
    _dialogs()
    app = QApplication.instance() or QApplication(sys.argv)
    window = BlastFoamApp()
    window.show()
    window.resize(1400, 900)
    _wait(app, 1.0)
    before = window.tab_2d.get_case_inputs()
    window.tab_2d.set_case_inputs(asdict(_inputs()))
    _wait(app, 0.5)
    base_cell = window.tab_2d.get_case_inputs().cell_size
    window.tabs.setCurrentWidget(window.tab_run_plan)
    _click(window, "Use current stage setup")
    _wait(app, 0.3)
    for _ in range(4):
        _click(window, "Add resolution")
        _wait(app, 0.1)
    _set(window, 1, 6, "12")
    _wait(app, 0.1)
    _set(window, 2, 2, "Fixed")
    _wait(app, 0.1)
    _set(window, 2, 3, "0.006641")
    _wait(app, 0.1)
    _set(window, 3, 4, "3")
    _wait(app, 0.2)
    finished = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_20261205_133255"
    if os.path.isdir(finished):
        window.tab_run_plan.plan.rows[2].case_dir = finished
    for index in (0, 1, 2):
        window.tab_run_plan.table.item(index, 0).setCheckState(Qt.Checked)
    report = {"base_cell_after_setup": base_cell, "rows_before_run": _statuses(window), "dialogs": DIALOGS}
    print("ROWS", json.dumps(report["rows_before_run"]), flush=True)
    _click(window, "Run selected")
    deadline = time.time() + 180
    next_note = time.time() + 5
    while time.time() < deadline:
        app.processEvents()
        rows = window.tab_run_plan.plan.rows
        busy = bool(window._plan_active_row) or bool(window._plan_queue) or window._prep_is_active() or (
            window.runner is not None and window.runner.isRunning()
        )
        if time.time() >= next_note:
            print("WAIT", [row.status for row in rows], "busy", busy, flush=True)
            next_note = time.time() + 5
        if rows and any(row.status == "failed" for row in rows) and not busy:
            break
        if len(rows) == 4 and rows[0].status in ("reused", "completed") and rows[1].status in ("reused", "completed") and rows[2].status in ("completed", "interrupted", "failed", "reused") and not busy:
            break
        time.sleep(0.2)
    report["rows_after_run"] = _statuses(window)
    report["status_bar"] = window.status_bar.lbl_status.text()
    report["dialogs"] = list(DIALOGS)
    report["base_cell_unchanged"] = window.tab_2d.get_case_inputs().cell_size == base_cell
    report["base_probe_count"] = len(window.tab_2d.get_case_inputs().probes)
    print("AFTER", json.dumps(report["rows_after_run"]), flush=True)
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (PROJECT, "GGUI Project (*.ggui.json)")
    window._on_save_model_as()
    _wait(app, 0.5)
    window.close()
    _wait(app, 0.5)
    reopened = BlastFoamApp()
    reopened.show()
    reopened.resize(1400, 900)
    QFileDialog.getOpenFileName = lambda *args, **kwargs: (PROJECT, "GGUI Project (*.ggui.json)")
    reopened._on_open_model()
    _wait(app, 0.8)
    reopened.tabs.setCurrentWidget(reopened.tab_run_plan)
    _wait(app, 0.3)
    plan = reopened.tab_run_plan
    for index in (0, 1):
        plan.table.item(index, 0).setCheckState(Qt.Checked)
    plan.gauges.clearSelection()
    for index in (0, 32):
        for column in range(3):
            item = plan.gauges.item(index, column)
            if item is not None:
                item.setSelected(True)
    plan.metric.setCurrentText("Peak overpressure")
    plan.run_a.setCurrentIndex(0)
    if plan.run_b.count() > 1:
        plan.run_b.setCurrentIndex(1)
    _wait(app, 0.8)
    report["reopened_rows"] = _statuses(reopened)
    report["comparison"] = _table_text(reopened)
    report["kind"] = plan.kind_label.text()
    pixmap = reopened.grab()
    report["screenshot"] = SHOT
    report["screenshot_saved"] = pixmap.save(SHOT)
    plan.metric.setCurrentText("Positive-phase impulse")
    _wait(app, 0.4)
    report["impulse_comparison"] = _table_text(reopened)
    names = [plan.run_a.itemText(i) for i in range(plan.run_a.count())]
    if len(names) >= 2:
        plan.metric.setCurrentText("Peak overpressure")
        plan.run_a.setCurrentText(names[1])
        plan.run_b.setCurrentText(names[0])
        _wait(app, 0.4)
        report["swapped_comparison"] = _table_text(reopened)
    plan.metric.setCurrentText("Pressure history")
    plan.gauges.clearSelection()
    for column in range(3):
        item = plan.gauges.item(0, column)
        if item is not None:
            item.setSelected(True)
    _wait(app, 0.4)
    history_shot = os.path.join(OUT, "stage2_run_plan_history.png")
    report["history_screenshot"] = history_shot
    report["history_screenshot_saved"] = reopened.grab().save(history_shot)
    report["project_reads"] = "run_plan" in read_project(PROJECT).get("gui_state", {})
    report["dialogs"] = list(DIALOGS)
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print("RUNPLAN_DONE", SHOT, flush=True)
    reopened.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
