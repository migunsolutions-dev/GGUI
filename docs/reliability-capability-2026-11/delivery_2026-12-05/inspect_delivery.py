"""Drive the delivered screens. Functional fixtures in this folder are not Stage 2 evidence."""
from __future__ import annotations

import json
import os
import shutil
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox

from main_new import BlastFoamApp

OUT = os.path.dirname(os.path.abspath(__file__))
REPORT = os.path.join(OUT, "delivery_report.json")
FACADE = os.path.join(ROOT, "docs", "reliability-capability-2026-11", "lsdyna_example", "facade_quads.txt")
REMAP_2D = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_valRemap_20261113_153140"
DIALOGS = []


def _dialogs() -> None:
    def record(kind):
        def inner(*args, **kwargs):
            text = str(args[2]) if len(args) >= 3 else ""
            DIALOGS.append(f"{kind}: {text[:500]}")
            print(kind, text[:500], flush=True)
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


def _shot(plotter, path: str) -> dict:
    import numpy as np

    plotter.screenshot(path)
    image = None
    try:
        from PIL import Image

        image = np.asarray(Image.open(path).convert("RGB"))
    except Exception:
        image = plotter.screenshot(return_img=True)
    dark = 1.0
    if image is not None and getattr(image, "size", 0):
        dark = float((image.max(axis=2) < 12).mean()) if image.ndim == 3 else 1.0
    return {"path": path, "dark_fraction": dark, "shape": list(image.shape) if image is not None else []}


def _table(tab) -> list:
    table = tab.table
    rows = []
    for row in range(table.rowCount()):
        rows.append([table.item(row, column).text() if table.item(row, column) else "" for column in range(table.columnCount())])
    return rows


def _save(window, path: str) -> None:
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (path, "GGUI Project (*.ggui.json)")
    window._on_save_model_as()


def _open(window, path: str) -> None:
    QFileDialog.getOpenFileName = lambda *args, **kwargs: (path, "GGUI Project (*.ggui.json)")
    window._on_open_model()


def _app_window(app) -> BlastFoamApp:
    window = BlastFoamApp()
    window.show()
    window.resize(1400, 900)
    _wait(app, 0.4)
    return window


def phase_viewport(app) -> dict:
    window = _app_window(app)
    window.tabs.setCurrentWidget(window.tab_3d)
    _wait(app, 0.8)
    tab = window.tab_3d
    tab.combo_surface.setCurrentText("maxX")
    tab.combo_load_quantity.setCurrentText("Peak reflected overpressure")
    _wait(app, 0.6)
    preview = _shot(tab.viewer._plotter, os.path.join(OUT, "wall_in_context.png"))
    window.grab().save(os.path.join(OUT, "wall_window.png"))
    preview["window"] = os.path.join(OUT, "wall_window.png")
    preview["selected"] = tab.viewer.selected_surface
    window.close()
    _wait(app, 0.2)
    return preview


def phase_remap(app) -> dict:
    window = _app_window(app)
    window.tabs.setCurrentWidget(window.tab_validation)
    tab = window.tab_validation
    tab.combo_mode.setCurrentText("Remap Validation")
    _wait(app, 0.3)
    report = {"real_case_present": os.path.isdir(REMAP_2D)}
    window.active_case_dir_2d = REMAP_2D
    tab.refresh_current_run(reset_manual=True)
    _wait(app, 1.0)
    report["real_table"] = _table(tab)
    report["real_status"] = tab.lbl_remap_times.text()
    tab.plot_canvas.grab().save(os.path.join(OUT, "remap_real.png"))
    window.grab().save(os.path.join(OUT, "remap_window.png"))
    tab.combo_remap_graph.setCurrentText("Cumulative")
    _wait(app, 0.8)
    report["cumulative_table"] = _table(tab)
    tab.plot_canvas.grab().save(os.path.join(OUT, "remap_cumulative.png"))
    window.active_case_dir_2d = os.path.join(OUT, "missing_case")
    tab.refresh_current_run(reset_manual=True)
    _wait(app, 0.4)
    report["missing_table"] = _table(tab)
    window.close()
    _wait(app, 0.2)
    return report


def phase_export(app) -> dict:
    window = _app_window(app)
    window.tabs.setCurrentWidget(window.tab_3d)
    _wait(app, 0.5)
    tab = window.tab_3d
    tab.edit_target_mesh.setText(FACADE)
    tab.btn_lsdyna.click()
    _wait(app, 0.4)
    tab.btn_write_loads.click()
    _wait(app, 0.3)
    report = {"table": _table_widget(tab.tbl_lsdyna), "note": tab.lbl_lsdyna_note.text()}
    tab.lsdyna_panel.grab().save(os.path.join(OUT, "export_panel.png"))
    written = os.path.join(os.path.dirname(FACADE), "loads.k")
    report["loads_k"] = written
    report["loads_written"] = os.path.isfile(written)
    window.close()
    _wait(app, 0.2)
    return report


def _table_widget(table) -> list:
    rows = []
    for row in range(table.rowCount()):
        rows.append([table.item(row, column).text() if table.item(row, column) else "" for column in range(table.columnCount())])
    return rows


def _configure_small(tab) -> None:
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
    tab.combo_write_control.setCurrentText("adjustableRunTime")
    tab.spin_write_time.setValue(5.0e-6)
    tab.rad_fixed_mesh.setChecked(True)
    for key, combo in tab.bound_combos.items():
        combo.setCurrentText("Reflecting" if key == "minZ" else "Transmitting")
    tab.grp_relief.setChecked(False)


def _wait_rows(app, plan_tab, seconds: float) -> list:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.processEvents()
        rows = plan_tab.plan.rows
        if rows and all(row.status in ("completed", "reused", "failed", "interrupted") for row in rows):
            return list(rows)
        time.sleep(0.2)
    return list(plan_tab.plan.rows)


def _row_dump(rows) -> list:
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


def phase_runplan(app) -> dict:
    window = _app_window(app)
    tab = window.tab_3d
    window.tabs.setCurrentWidget(tab)
    _wait(app, 0.4)
    _configure_small(tab)
    window.probes_model.add_probe("East", 0.07, 0.04, 0.04)
    before = {
        "mass": tab.c_mass.value(),
        "cell": tab.scell.value(),
        "end": tab.spin_end.value(),
        "domain": [tab.sx1.value(), tab.sx2.value()],
    }
    window.tabs.setCurrentWidget(window.tab_run_plan)
    plan = window.tab_run_plan
    plan.stage.setCurrentText("3D")
    _wait(app, 0.2)
    for button in plan.findChildren(type(tab.btn_lsdyna)):
        if button.text() == "Use current stage setup":
            button.click()
    _wait(app, 0.2)
    plan.add_resolution()
    plan.add_resolution()
    plan.table.item(0, 2).setText("Fixed")
    plan.table.item(1, 2).setText("AMR")
    plan.table.item(1, 4).setText("1")
    _wait(app, 0.2)
    plan.table.item(0, 0).setCheckState(2)
    plan.table.item(1, 0).setCheckState(2)
    for button in plan.findChildren(type(tab.btn_lsdyna)):
        if button.text() == "Run selected":
            button.click()
            break
    rows = _wait_rows(app, plan, 900)
    first = _row_dump(rows)
    for button in plan.findChildren(type(tab.btn_lsdyna)):
        if button.text() == "Run selected":
            button.click()
            break
    rows = _wait_rows(app, plan, 180)
    second = _row_dump(rows)
    after = {
        "mass": tab.c_mass.value(),
        "cell": tab.scell.value(),
        "end": tab.spin_end.value(),
        "domain": [tab.sx1.value(), tab.sx2.value()],
    }
    project = os.path.join(OUT, "delivery_runplan.ggui.json")
    _save(window, project)
    _wait(app, 0.5)
    window.close()
    _wait(app, 0.3)
    return {"before": before, "after": after, "preserved": before == after, "first": first, "second": second, "project": project, "dialogs": list(DIALOGS)}


def _wait_status(app, window, seconds: float) -> str:
    deadline = time.time() + seconds
    seen_busy = False
    last = ""
    while time.time() < deadline:
        app.processEvents()
        last = window.status_bar.lbl_status.text()
        lowered = last.lower()
        if any(word in lowered for word in ("generat", "initial", "running", "mesh", "solver")):
            seen_busy = True
        finished = (
            "initialized" in lowered
            or "complete" in lowered
            or "fail" in lowered
            or lowered == "ready"
            or lowered.startswith("end")
            or "stopped" in lowered
        )
        if seen_busy and finished and "initializing" not in lowered and "generating" not in lowered and "running" not in lowered:
            return last
        time.sleep(0.2)
    return last


def _run_short(app, window, tab) -> str:
    tab.btn_init.click()
    init_status = _wait_status(app, window, 300)
    tab.btn_exact_end.click()
    return _wait_status(app, window, 400)


def phase_relief(app) -> dict:
    window = _app_window(app)
    tab = window.tab_3d
    window.tabs.setCurrentWidget(tab)
    _wait(app, 0.4)
    _configure_small(tab)
    window.probes_model.add_probe("East", 0.07, 0.04, 0.04)
    tab.grp_relief.setChecked(True)
    tab.radio_relief_higher.setChecked(True)
    tab.spin_relief_p.setValue(1.0e12)
    closed_status = _run_short(app, window, tab)
    closed_case = getattr(window, "active_case_dir_3d", "")
    closed_project = os.path.join(OUT, "delivery_relief_closed.ggui.json")
    _save(window, closed_project)
    _wait(app, 0.3)
    tab.spin_relief_p.setValue(2.0e5)
    open_status = _run_short(app, window, tab)
    open_case = getattr(window, "active_case_dir_3d", "")
    open_project = os.path.join(OUT, "delivery_relief_open.ggui.json")
    _save(window, open_project)
    _wait(app, 0.3)
    window.tab_time_history._run_cases["3d"] = open_case or ""
    added = window.tab_time_history.load_completed_case(open_case or "")
    window.tabs.setCurrentWidget(window.tab_time_history)
    _wait(app, 0.8)
    window.tab_time_history.canvas.grab().save(os.path.join(OUT, "relief_history.png"))
    window.close()
    return {
        "closed_status": closed_status,
        "closed_case": closed_case,
        "closed_project": closed_project,
        "open_status": open_status,
        "open_case": open_case,
        "open_project": open_project,
        "history_series": added,
        "dialogs": list(DIALOGS),
    }


def phase_field(app, case_dir: str) -> dict:
    window = _app_window(app)
    window.tabs.setCurrentWidget(window.tab_3d)
    _wait(app, 0.6)
    tab = window.tab_3d
    tab.viewer.surface_loads_active = False
    tab.viewer.sections = []
    tab.viewer.load_case(case_dir, charge_center=(0.04, 0.04, 0.04), cell_size=0.005)
    tab.viewer.is_simulating = True
    tab.viewer.refresh_view()
    _wait(app, 1.5)
    field = _shot(tab.viewer._plotter, os.path.join(OUT, "runplan_field.png"))
    tab.viewer.surface_loads_active = True
    tab.viewer.selected_surface = "maxX"
    tab.viewer._last_refresh_time = None
    tab.viewer._first_load = True
    tab.viewer.refresh_view()
    _wait(app, 1.0)
    wall = _shot(tab.viewer._plotter, os.path.join(OUT, "runplan_wall.png"))
    window.close()
    return {"field": field, "wall": wall, "case": case_dir}


def main() -> int:
    _dialogs()
    app = QApplication.instance() or QApplication([])
    report = {}
    for name, func in (("viewport", phase_viewport), ("remap", phase_remap), ("export", phase_export)):
        try:
            report[name] = func(app)
        except Exception as exc:
            report[name] = {"error": repr(exc)}
            print("PHASE_FAIL", name, exc, flush=True)
        with open(REPORT, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print("PHASE", name, flush=True)
    if len(sys.argv) > 1 and sys.argv[1] == "screens":
        print("SCREENS_DONE", flush=True)
        return 0
    try:
        report["runplan"] = phase_runplan(app)
    except Exception as exc:
        report["runplan"] = {"error": repr(exc), "dialogs": list(DIALOGS)}
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print("RUNPLAN_DONE", flush=True)
    try:
        report["relief"] = phase_relief(app)
    except Exception as exc:
        report["relief"] = {"error": repr(exc), "dialogs": list(DIALOGS)}
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print("RELIEF_DONE", flush=True)
    case = ""
    for row in report.get("runplan", {}).get("first", []):
        if row.get("status") == "completed" and row.get("case"):
            case = row["case"]
            break
    if case:
        try:
            report["field"] = phase_field(app, case)
        except Exception as exc:
            report["field"] = {"error": repr(exc)}
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print("FIELD_DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
