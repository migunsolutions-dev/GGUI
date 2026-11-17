"""Shown-window check of tab contents after one short 2D run.

Status text alone is not the evidence. The script reads gauges, validation
modes, the log, nested panels, and the other dimensions after the run.
"""
from __future__ import annotations

import json
import os
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox, QTableWidgetItem

from main_new import BlastFoamApp
from models_2d import SimulationState2D

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage1_verify"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live-gui")
CASE_3D = os.path.join(ROOT, "Case_3D_20261110_105121")


def _dialog(*args, **_kwargs):
    print("DIALOG", [str(arg)[:180] for arg in args[:3]])
    return QMessageBox.Ok


def _wait(app, seconds, until=None):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.05)
    return False


def _pump(app, seconds=0.4):
    _wait(app, seconds)


def _rows(table):
    rows = []
    for row in range(table.rowCount()):
        rows.append(
            [
                "" if table.item(row, col) is None else table.item(row, col).text()
                for col in range(table.columnCount())
            ]
        )
    return rows


def main() -> int:
    os.makedirs(ROOT, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    for name in ("information", "warning", "critical", "question", "about"):
        setattr(QMessageBox, name, staticmethod(_dialog))
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
    QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
    app = QApplication.instance() or QApplication([])
    window = BlastFoamApp()
    window.base_projects_path = ROOT
    window.service.base_projects_path = ROOT
    window.resize(1440, 900)
    window.show()
    _pump(app, 0.3)
    tab = window.tab_2d
    one = window.tab_1d
    three = window.tab_3d
    report = {
        "baseline_1d": {
            "radius": one.spin_radius.value(),
            "mass": one.spin_mass.value(),
        },
        "baseline_3d": {
            "dynamic": three.rad_dyn_mesh.isChecked(),
            "mass": three.c_mass.value(),
            "center": [three.cx.value(), three.cy.value(), three.cz.value()],
            "obstacles": three.tbl_obs.rowCount(),
        },
    }
    window.tabs.setCurrentWidget(tab)
    tab.cmb_source.setCurrentText("Direct Charge")
    tab.cmb_mesh_mode.setCurrentText("Fixed Mesh")
    tab.cmb_method.setCurrentText("JWL")
    tab.cmb_shape.setCurrentText("Sphere")
    tab.spin_radius.setValue(0.18)
    tab.spin_height.setValue(0.24)
    tab.spin_cell.setValue(0.015)
    tab.spin_hob.setValue(0.12)
    tab.spin_det_height.setValue(0.12)
    tab.spin_mass.setValue(1.0)
    tab.spin_density.setValue(1630.0)
    tab.spin_end_time.setValue(2.0e-5)
    tab.spin_cores.setValue(1)
    tab.chk_partial.setChecked(True)
    tab.chk_view_probes.setChecked(False)
    if os.environ.get("SKIP_PROBE") != "1":
        tab.tbl_probes.insertRow(0)
        for col, text in enumerate(("P1", "0.15", "0.12")):
            tab.tbl_probes.setItem(0, col, QTableWidgetItem(text))
    _pump(app, 0.3)
    window.on_initialize_model_2d(tab.get_case_inputs())
    _wait(
        app,
        240,
        lambda: (not window._prep_is_active())
        and tab.simulation_state != SimulationState2D.INITIALIZING,
    )
    case = window.active_case_dir_2d or ""
    report["case"] = case
    report["state_after_init"] = tab.simulation_state.value
    report["notice_after_init"] = tab.lbl_charge_representation.text()
    window.run_2d_process_exact_end()
    _wait(app, 180, lambda: window.runner is None or not window.runner.isRunning())
    _pump(app, 0.5)
    report["status_after_run"] = window.status_bar.lbl_status.text()
    report["state_after_run"] = tab.simulation_state.value

    tab.input_tabs.setCurrentIndex(1)
    _pump(app, 0.2)
    report["output_probe_rows"] = _rows(tab.tbl_probes)
    report["output_pressure_checked"] = tab.output_checks["p"].isChecked()
    tab.input_tabs.setCurrentIndex(0)

    window.tabs.setCurrentWidget(window.tab_time_history)
    history = window.tab_time_history
    history.chk_1d.setChecked(False)
    history.chk_3d.setChecked(False)
    history.chk_2d.setChecked(True)
    _pump(app, 0.4)
    report["history_status"] = window.status_bar.lbl_status.text()
    report["history_gauges"] = _rows(history.tbl_gauges)
    report["history_case_2d"] = history._run_cases.get("2d", "")
    if history.tbl_gauges.rowCount():
        history.tbl_gauges.selectRow(0)
        history.add_selected()
    _pump(app, 1.0)
    report["history_plot_lines"] = len(history.canvas.axes.lines)
    history.workspace_tabs.setCurrentIndex(1)
    report["history_add_data_button"] = history.workspace_tabs.tabText(1)
    history.workspace_tabs.setCurrentIndex(2)
    report["history_legend_checked"] = history.chk_show_legend.isChecked()
    history.workspace_tabs.setCurrentIndex(0)
    window.grab().save(os.path.join(OUT, "20_time_history_contents.png"))

    window.tabs.setCurrentWidget(window.tab_validation)
    validation = window.tab_validation
    _pump(app, 0.8)
    report["validation_source"] = validation.lbl_source.text()
    report["validation_status_kb"] = validation.lbl_status.text()
    report["validation_kb_mass"] = validation.spin_kb_mass.value()
    report["validation_kb_info"] = validation.lbl_kb_info.text()[:400]
    report["validation_case_2d"] = validation._snapshot.case_2d
    modes = [validation.combo_mode.itemText(i) for i in range(validation.combo_mode.count())]
    report["validation_modes"] = modes
    mode_status = {}
    for mode in modes:
        validation.combo_mode.setCurrentText(mode)
        _pump(app, 0.6)
        mode_status[mode] = validation.lbl_status.text()[:300]
    report["validation_mode_status"] = mode_status
    window.grab().save(os.path.join(OUT, "21_validation_contents.png"))

    window.tabs.setCurrentWidget(window.tab_jotter)
    _pump(app, 0.4)
    log_text = window.tab_jotter.text_view.toPlainText()
    report["jotter_path"] = window.tab_jotter.lbl_path.text()
    report["jotter_chars"] = len(log_text)
    report["jotter_has_end"] = "End" in log_text
    report["jotter_has_fatal"] = "FOAM FATAL" in log_text
    report["status_on_jotter"] = window.status_bar.lbl_status.text()

    for name, widget in (
        ("pi", window.tab_pi_curves),
        ("monte", window.tab_monte_carlo),
        ("plotter", window.tab_plotter),
    ):
        window.tabs.setCurrentWidget(widget)
        _pump(app, 0.15)
        label = widget.findChild(type(window.status_bar.lbl_status).__bases__[0]) if False else None
        from PyQt5.QtWidgets import QLabel

        texts = [child.text() for child in widget.findChildren(QLabel)]
        report[name] = texts
        report[f"status_on_{name}"] = window.status_bar.lbl_status.text()

    window.tabs.setCurrentWidget(one)
    _pump(app, 0.2)
    report["after_1d"] = {
        "radius": one.spin_radius.value(),
        "mass": one.spin_mass.value(),
        "status": window.status_bar.lbl_status.text(),
    }
    window.tabs.setCurrentWidget(three)
    three.settings_tabs.setCurrentIndex(1)
    three.ctrl_tabs.setCurrentIndex(1)
    _pump(app, 0.2)
    three.ctrl_tabs.setCurrentIndex(2)
    before_sections = three.tbl_sec.rowCount()
    three._add_default_section()
    added = three.tbl_sec.rowCount()
    if added:
        three.tbl_sec.selectRow(added - 1)
    three._del_section()
    three.rad_ortho.setChecked(True)
    ortho = three.rad_ortho.isChecked()
    three.rad_persp.setChecked(True)
    report["after_3d"] = {
        "dynamic": three.rad_dyn_mesh.isChecked(),
        "mass": three.c_mass.value(),
        "center": [three.cx.value(), three.cy.value(), three.cz.value()],
        "obstacles": three.tbl_obs.rowCount(),
        "sections_before": before_sections,
        "sections_after_add": added,
        "sections_after_remove": three.tbl_sec.rowCount(),
        "ortho_toggled": ortho,
        "perspective_restored": three.rad_persp.isChecked(),
        "warning": three.btn_warning_summary.text(),
        "warning_detail": three.btn_warning_summary.toolTip(),
        "status": window.status_bar.lbl_status.text(),
    }
    three.settings_tabs.setCurrentIndex(0)
    three.ctrl_tabs.setCurrentIndex(0)

    window.tabs.setCurrentWidget(tab)
    _pump(app, 0.2)
    report["back_on_2d"] = {
        "state": tab.simulation_state.value,
        "partial": tab.chk_partial.isChecked(),
        "notice": tab.lbl_charge_representation.text(),
        "probe_rows": tab.tbl_probes.rowCount(),
        "status": window.status_bar.lbl_status.text(),
    }
    tab.spin_mass.setValue(2.0)
    _pump(app, 0.3)
    report["after_mass_edit"] = {"state": tab.simulation_state.value, "mass": tab.spin_mass.value()}
    window.tabs.setCurrentWidget(validation)
    _pump(app, 0.6)
    report["validation_after_stale"] = {
        "source": validation.lbl_source.text(),
        "status": validation.lbl_status.text()[:300],
        "kb_mass": validation.spin_kb_mass.value(),
        "case_2d": validation._snapshot.case_2d,
    }
    window.tabs.setCurrentWidget(history)
    _pump(app, 0.3)
    report["history_after_stale"] = {
        "case_2d": history._run_cases.get("2d", ""),
        "plot_lines": len(history.canvas.axes.lines),
        "gauge_rows": history.tbl_gauges.rowCount(),
    }
    if os.path.isdir(CASE_3D):
        loaded = history.load_completed_case(CASE_3D)
        _pump(app, 0.4)
        report["loaded_3d_series"] = loaded
        report["import_sources"] = history.lst_import_sources.count()
    print(json.dumps(report, indent=2, default=str))
    ok = (
        report["state_after_run"] in {"Completed", "Done"}
        or report["status_after_run"] == "Done"
    ) and report["history_plot_lines"] > 0 and not report["jotter_has_fatal"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
