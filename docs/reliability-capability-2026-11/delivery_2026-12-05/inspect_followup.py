"""Second pass: relief panel, reuse, serial AMR, and the visible field."""
from __future__ import annotations

import json
import os
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox

from main_new import BlastFoamApp
from validation.probes import merged_probe_history

OUT = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(OUT, "followup_report.json")
FIXED = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_3D_20261205_184732"
DIALOGS = []


def _dialogs() -> None:
    def record(kind):
        def inner(*args, **kwargs):
            text = str(args[2]) if len(args) >= 3 else ""
            DIALOGS.append(f"{kind}: {text[:400]}")
            print(kind, text[:240], flush=True)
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


def _window(app) -> BlastFoamApp:
    window = BlastFoamApp()
    window.show()
    window.resize(1400, 900)
    _wait(app, 0.4)
    return window


def _shot(plotter, path: str) -> dict:
    import numpy as np
    from PIL import Image

    plotter.render()
    plotter.screenshot(path)
    image = np.asarray(Image.open(path).convert("RGB"))
    return {"path": path, "dark_fraction": float((image.max(axis=2) < 12).mean()), "shape": list(image.shape)}


def _configure(tab) -> None:
    tab.sx1.setValue(0.0)
    tab.sx2.setValue(0.08)
    tab.sy1.setValue(0.0)
    tab.sy2.setValue(0.08)
    tab.sz1.setValue(0.0)
    tab.sz2.setValue(0.08)
    tab.scell.setValue(0.005)
    tab.c_mass.setValue(0.05)
    tab.cx.setValue(0.04)
    tab.cy.setValue(0.04)
    tab.cz.setValue(0.04)
    tab.spin_end.setValue(4.0e-5)
    tab.spin_cores.setValue(1)
    tab.combo_write_control.setCurrentText("adjustableRunTime")
    tab.spin_write_time.setValue(5.0e-6)
    tab.rad_fixed_mesh.setChecked(True)
    for key, combo in tab.bound_combos.items():
        combo.setCurrentText("Reflecting" if key == "minZ" else "Transmitting")


def _wait_status(app, window, seconds: float) -> str:
    deadline = time.time() + seconds
    seen_busy = False
    last = ""
    while time.time() < deadline:
        app.processEvents()
        last = window.status_bar.lbl_status.text()
        lowered = last.lower()
        if any(word in lowered for word in ("generat", "initializ", "running", "mesh", "solver")):
            seen_busy = True
        finished = any(word in lowered for word in ("initialized", "complete", "fail", "ready", "stopped")) or lowered.startswith("end")
        if seen_busy and finished and "initializing" not in lowered and "generating" not in lowered and "running" not in lowered:
            return last
        time.sleep(0.2)
    return last


def _solve(app, window, tab) -> str:
    before = len(DIALOGS)
    tab.btn_init.click()
    status = _wait_status(app, window, 300)
    print("INIT", status, flush=True)
    if "fail" in status.lower() or any("critical" in item for item in DIALOGS[before:]):
        return status
    tab.btn_exact_end.click()
    status = _wait_status(app, window, 400)
    print("RUN", status, flush=True)
    return status


def _save(window, path: str) -> None:
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (path, "GGUI Project (*.ggui.json)")
    window._on_save_model_as()


def phase_field(app) -> dict:
    window = _window(app)
    window.tabs.setCurrentWidget(window.tab_3d)
    _wait(app, 0.8)
    viewer = window.tab_3d.viewer
    viewer.surface_loads_active = False
    viewer.load_case(FIXED, charge_center=(0.04, 0.04, 0.04), cell_size=0.005)
    viewer.is_simulating = True
    viewer._last_refresh_time = None
    viewer.refresh_view()
    _wait(app, 1.2)
    field = _shot(viewer._plotter, os.path.join(OUT, "runplan_field.png"))
    viewer.surface_loads_active = True
    viewer.selected_surface = "maxX"
    viewer._last_refresh_time = None
    viewer._first_load = True
    viewer.refresh_view()
    _wait(app, 0.8)
    wall = _shot(viewer._plotter, os.path.join(OUT, "runplan_wall.png"))
    locations, times, columns = merged_probe_history(FIXED, "probes3d", "p")
    shown = window.tab_time_history.load_completed_case(FIXED)
    series = [item.values[-1] for item in window.tab_time_history._imported if item.field == "p"]
    file_last = float(columns[0][-1]) if columns and columns[0] else None
    window.tabs.setCurrentWidget(window.tab_time_history)
    _wait(app, 0.5)
    window.tab_time_history.canvas.grab().save(os.path.join(OUT, "gauge_history.png"))
    window.close()
    return {
        "field": field,
        "wall": wall,
        "probe_location": locations[:1],
        "probe_last_p": file_last,
        "history_last_overpressure": series[:1],
        "history_series": shown,
        "gauge_matches_file": bool(series) and file_last is not None and abs((series[0] + 101325.0) - file_last) < 1.0,
    }


def phase_relief(app) -> dict:
    window = _window(app)
    tab = window.tab_3d
    window.tabs.setCurrentWidget(tab)
    _wait(app, 0.4)
    _configure(tab)
    window.probes_model.add_probe("East", 0.07, 0.04, 0.04)
    tab.grp_relief.setChecked(True)
    tab.radio_relief_higher.setChecked(True)
    tab.spin_relief_p.setValue(1.0e12)
    closed_status = _solve(app, window, tab)
    closed = getattr(window, "active_case_dir_3d", "")
    _save(window, os.path.join(OUT, "delivery_relief_closed.ggui.json"))
    tab.spin_relief_p.setValue(2.0e5)
    open_status = _solve(app, window, tab)
    opened = getattr(window, "active_case_dir_3d", "")
    _save(window, os.path.join(OUT, "delivery_relief_open.ggui.json"))
    window.tab_time_history._run_cases["3d"] = opened or ""
    window.tab_time_history.load_completed_case(opened or "")
    window.tabs.setCurrentWidget(window.tab_time_history)
    _wait(app, 0.6)
    window.tab_time_history.canvas.grab().save(os.path.join(OUT, "relief_history.png"))
    window.close()
    return {"closed_status": closed_status, "closed_case": closed, "open_status": open_status, "open_case": opened}


def phase_reuse(app) -> dict:
    window = _window(app)
    tab = window.tab_3d
    window.tabs.setCurrentWidget(tab)
    _wait(app, 0.3)
    _configure(tab)
    window.probes_model.add_probe("East", 0.07, 0.04, 0.04)
    tab.grp_relief.setChecked(False)
    plan = window.tab_run_plan
    window.tabs.setCurrentWidget(plan)
    plan.stage.setCurrentText("3D")
    _wait(app, 0.2)
    for button in plan.findChildren(type(tab.btn_init)):
        if button.text() == "Use current stage setup":
            button.click()
    plan.add_resolution()
    plan.table.item(0, 2).setText("Fixed")
    plan.table.item(0, 0).setCheckState(2)
    for button in plan.findChildren(type(tab.btn_init)):
        if button.text() == "Run selected":
            button.click()
            break
    first = _rows(app, plan, 500)
    print("REUSE_FIRST", first, flush=True)
    for button in plan.findChildren(type(tab.btn_init)):
        if button.text() == "Run selected":
            button.click()
            break
    second = _rows(app, plan, 180)
    print("REUSE_SECOND", second, flush=True)
    plan.add_resolution()
    plan.table.item(1, 2).setText("AMR")
    plan.table.item(1, 4).setText("1")
    plan.table.item(0, 0).setCheckState(0)
    plan.table.item(1, 0).setCheckState(2)
    for button in plan.findChildren(type(tab.btn_init)):
        if button.text() == "Run selected":
            button.click()
            break
    amr = _rows(app, plan, 500)
    print("AMR", amr, flush=True)
    project = os.path.join(OUT, "delivery_runplan.ggui.json")
    _save(window, project)
    base = {"mass": tab.c_mass.value(), "cell": tab.scell.value(), "relief": tab.grp_relief.isChecked()}
    window.close()
    _wait(app, 0.3)
    reopened = _window(app)
    QFileDialog.getOpenFileName = lambda *args, **kwargs: (project, "GGUI Project (*.ggui.json)")
    reopened._on_open_model()
    _wait(app, 0.6)
    again = [
        {"name": row.name, "status": row.status, "case": row.case_dir, "fingerprint": row.result_fingerprint}
        for row in reopened.tab_run_plan.plan.rows
    ]
    reopened.close()
    return {"first": first, "second": second, "amr": amr, "base": base, "reopened": again, "project": project}


def _rows(app, plan, seconds: float) -> list:
    started = {row.row_id: row.status for row in plan.plan.rows}
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        rows = plan.plan.rows
        changed = any(row.status != started.get(row.row_id) for row in rows)
        terminal = rows and all(row.status in ("completed", "reused", "failed", "interrupted") for row in rows)
        if changed and terminal:
            return [
                {"name": row.name, "status": row.status, "case": row.case_dir, "fingerprint": row.result_fingerprint, "mesh": row.mesh_mode}
                for row in rows
            ]
        time.sleep(0.2)
    return [
        {"name": row.name, "status": row.status, "case": row.case_dir, "fingerprint": row.result_fingerprint}
        for row in plan.plan.rows
    ]


def main() -> int:
    _dialogs()
    app = QApplication.instance() or QApplication([])
    report = {}
    for name, func in (("field", phase_field), ("relief", phase_relief), ("reuse", phase_reuse)):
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
    raise SystemExit(main())
