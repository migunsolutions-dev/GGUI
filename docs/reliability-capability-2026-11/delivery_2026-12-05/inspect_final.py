"""Clean reuse, one serial AMR row, and the closed and opening panel."""
from __future__ import annotations

import json
import os
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox

from inspect_followup import FIXED, OUT, _configure, _shot, _solve, _wait, _window
from validation.burst_panel import recorded_opening

REPORT = os.path.join(OUT, "final_report.json")
DIALOGS = []


def _dialogs() -> None:
    def record(kind):
        def inner(*args, **kwargs):
            text = str(args[2]) if len(args) >= 3 else ""
            DIALOGS.append(f"{kind}: {text[:300]}")
            print(kind, text[:200], flush=True)
            return QMessageBox.Ok

        return inner

    QMessageBox.critical = record("critical")
    QMessageBox.warning = record("warning")
    QMessageBox.information = record("information")


def _dump(rows) -> list:
    return [
        {
            "name": row.name,
            "status": row.status,
            "case": row.case_dir,
            "fingerprint": row.result_fingerprint,
            "mesh": row.mesh_mode,
        }
        for row in rows
    ]


def _wait_rows(app, plan, seconds: float) -> list:
    started = {row.row_id: row.status for row in plan.plan.rows}
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        rows = list(plan.plan.rows)
        changed = any(row.status != started.get(row.row_id) for row in rows)
        if changed and rows and all(row.status in ("completed", "reused", "failed", "interrupted") for row in rows):
            return _dump(rows)
        time.sleep(0.2)
    return _dump(plan.plan.rows)


def _click(plan, label: str) -> None:
    from PyQt5.QtWidgets import QPushButton

    for button in plan.findChildren(QPushButton):
        if button.text() == label:
            button.click()
            return
    raise RuntimeError(label)


def _prepare(app):
    window = _window(app)
    tab = window.tab_3d
    window.tabs.setCurrentWidget(tab)
    _wait(app, 0.3)
    window.probes_model._probes.clear()
    _configure(tab)
    window.probes_model.add_probe("East", 0.07, 0.04, 0.04)
    return window, tab


def phase_label(app) -> dict:
    window = _window(app)
    window.tabs.setCurrentWidget(window.tab_3d)
    _wait(app, 0.6)
    viewer = window.tab_3d.viewer
    viewer.surface_loads_active = True
    viewer.selected_surface = "maxX"
    viewer.load_case(FIXED, charge_center=(0.04, 0.04, 0.04), cell_size=0.005)
    viewer.is_simulating = True
    viewer._first_load = True
    viewer._last_refresh_time = None
    viewer.refresh_view()
    _wait(app, 1.0)
    shot = _shot(viewer._plotter, os.path.join(OUT, "runplan_wall.png"))
    window.close()
    return shot


def phase_plan(app) -> dict:
    window, tab = _prepare(app)
    tab.grp_relief.setChecked(False)
    plan = window.tab_run_plan
    window.tabs.setCurrentWidget(plan)
    plan.stage.setCurrentText("3D")
    _wait(app, 0.2)
    _click(plan, "Use current stage setup")
    plan.add_resolution()
    plan.table.item(0, 2).setText("Fixed")
    plan.table.item(0, 0).setCheckState(2)
    _click(plan, "Run selected")
    first = _wait_rows(app, plan, 400)
    print("FIRST", first, flush=True)
    _click(plan, "Run selected")
    second = _wait_rows(app, plan, 120)
    print("SECOND", second, flush=True)
    plan.add_resolution()
    plan.table.item(1, 2).setText("AMR")
    plan.table.item(1, 4).setText("1")
    plan.table.item(0, 0).setCheckState(0)
    plan.table.item(1, 0).setCheckState(2)
    _click(plan, "Run selected")
    adapted = _wait_rows(app, plan, 400)
    print("AMR", adapted, flush=True)
    path = os.path.join(OUT, "delivery_runplan.ggui.json")
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (path, "GGUI Project (*.ggui.json)")
    window._on_save_model_as()
    _wait(app, 0.4)
    window.close()
    return {"first": first, "second": second, "amr": adapted, "project": path}


def phase_relief(app) -> dict:
    window, tab = _prepare(app)
    tab.grp_relief.setChecked(True)
    tab.radio_relief_higher.setChecked(True)
    tab.spin_relief_p.setValue(1.0e12)
    closed_status = _solve(app, window, tab)
    closed = getattr(window, "active_case_dir_3d", "")
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (os.path.join(OUT, "delivery_relief_closed.ggui.json"), "")
    window._on_save_model_as()
    tab.spin_relief_p.setValue(2.0e5)
    open_status = _solve(app, window, tab)
    opened = getattr(window, "active_case_dir_3d", "")
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (os.path.join(OUT, "delivery_relief_open.ggui.json"), "")
    window._on_save_model_as()
    window.tab_time_history._run_cases["3d"] = opened or ""
    window.tab_time_history.load_completed_case(opened or "")
    window.tabs.setCurrentWidget(window.tab_time_history)
    _wait(app, 0.8)
    window.tab_time_history.canvas.grab().save(os.path.join(OUT, "relief_history.png"))
    window.close()
    return {
        "closed_status": closed_status,
        "closed_case": closed,
        "closed_opening": recorded_opening(closed) if closed else None,
        "open_status": open_status,
        "open_case": opened,
        "open_opening": recorded_opening(opened) if opened else None,
    }


def main() -> int:
    _dialogs()
    app = QApplication.instance() or QApplication([])
    report = {}
    for name, func in (("label", phase_label), ("plan", phase_plan), ("relief", phase_relief)):
        try:
            report[name] = func(app)
        except Exception as exc:
            report[name] = {"error": repr(exc)}
            print("FAIL", name, exc, flush=True)
        report["dialogs"] = list(DIALOGS)
        with open(REPORT, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print("DONE", name, flush=True)
    return 0


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    raise SystemExit(main())
