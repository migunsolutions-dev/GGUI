"""Shown-window check for the two 2D fixes.

Uses the real BlastFoam window, not the offscreen platform. Writes screenshots
and a JSON report next to this script. Does not change production JWL.
"""
from __future__ import annotations

import json
import os
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import QApplication, QMessageBox

from completion_1d import END_TIME_BEFORE_WAVE_STATUS
from main_new import BlastFoamApp
from material_catalog import MATERIALS
from models_2d import SimulationState2D


ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage1_verify"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live-gui")


def _dialog(*args, **_kwargs):
    print("DIALOG", [str(arg)[:240] for arg in args[:3]])
    return QMessageBox.Ok


def _pump(app, seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def _wait(app, predicate, timeout):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.05)
    return False


def _table_text(table):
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
    app = QApplication.instance() or QApplication([])
    window = BlastFoamApp()
    window.base_projects_path = ROOT
    window.resize(1440, 900)
    window.show()
    _pump(app, 1.0)
    report = {"materials_rho_before": MATERIALS["TNT"]["rho"]}
    tab = window.tab_2d
    window.tabs.setCurrentWidget(tab)
    _pump(app, 0.3)
    tab.cmb_source.setCurrentText("Direct Charge")
    tab.cmb_mesh_mode.setCurrentText("Fixed Mesh")
    tab.cmb_method.setCurrentText("Ideal-Gas")
    tab.spin_radius.setValue(0.18)
    tab.spin_height.setValue(0.24)
    tab.spin_cell.setValue(0.015)
    tab.spin_hob.setValue(0.12)
    tab.spin_mass.setValue(1.0)
    tab.spin_density.setValue(1630.0)
    tab.spin_end_time.setValue(2.0e-6)
    tab.radio_stop_radius.setChecked(True)
    tab._add_probe()
    tab.tbl_probes.item(0, 0).setText("near")
    tab.tbl_probes.item(0, 1).setText("0.08")
    tab.tbl_probes.item(0, 2).setText("0.12")
    linked = os.path.join(ROOT, "linked_1d_not_this_case")
    os.makedirs(linked, exist_ok=True)
    with open(os.path.join(linked, "ggui_remap_handoff.json"), "w", encoding="utf-8") as handle:
        json.dump({"remap_radius_m": 1.0, "handoff_radius_m": 0.9}, handle)
    tab._last_1d_case_dir = linked
    window.active_case_dir_1d = linked
    _pump(app, 0.4)
    report["notice_before_init"] = tab.lbl_charge_representation.text()
    report["density_spin_before"] = tab.spin_density.value()
    window.grab().save(os.path.join(OUT, "01_before_init.png"))

    window.on_initialize_model_2d(tab.get_case_inputs())
    ready = _wait(
        app,
        lambda: (not window._prep_is_active())
        and tab.simulation_state != SimulationState2D.INITIALIZING,
        240,
    )
    _pump(app, 0.5)
    report["init_finished"] = ready
    report["state_after_init"] = tab.simulation_state.value
    report["status_after_init"] = window.status_bar.lbl_status.text()
    report["density_spin_after_init"] = tab.spin_density.value()
    report["materials_rho_after_init"] = MATERIALS["TNT"]["rho"]
    report["notice_after_init"] = tab.lbl_charge_representation.text()
    case_dir = window.active_case_dir_2d or ""
    report["case_dir"] = case_dir
    if case_dir and os.path.isfile(os.path.join(case_dir, "case_2d.json")):
        with open(os.path.join(case_dir, "case_2d.json"), encoding="utf-8") as handle:
            meta = json.load(handle)
        report["case_initialization_source"] = meta.get("initialization_source")
        report["ideal_gas_source"] = meta.get("ideal_gas_source")
        report["mapping"] = meta.get("mapping")
    window.grab().save(os.path.join(OUT, "02_after_init.png"))
    if tab.simulation_state != SimulationState2D.INITIALIZED:
        _write(report)
        return 1

    window.run_2d_process_exact_end()
    started = _wait(app, lambda: window.runner is not None, 30)
    report["run_started"] = started
    finished = _wait(app, lambda: window.runner is None and started, 240)
    _pump(app, 0.8)
    report["run_finished"] = finished
    report["status_after_finish"] = window.status_bar.lbl_status.text()
    report["status_tooltip"] = window.status_bar.lbl_status.toolTip()
    report["state_label"] = tab.lbl_state.text()
    report["state_after_run"] = tab.simulation_state.value
    window.grab().save(os.path.join(OUT, "03_after_finish_2d.png"))

    seen = {}
    for name, widget in (
        ("time_history", window.tab_time_history),
        ("validation", window.tab_validation),
        ("geometry_1d", window.tab_1d),
        ("general_3d", window.tab_3d),
        ("jotter", window.tab_jotter),
        ("cylindrical_2d", tab),
    ):
        window.tabs.setCurrentWidget(widget)
        _pump(app, 0.4)
        seen[name] = window.status_bar.lbl_status.text()
        window.grab().save(os.path.join(OUT, f"04_tab_{name}.png"))
    report["status_after_tabs"] = seen
    validation = window.tab_validation
    validation.combo_mode.setCurrentText("Remap Validation")
    _pump(app, 0.4)
    report["remap_status"] = validation.lbl_status.text()
    validation.combo_mode.setCurrentText("Kingery-Bulmash")
    _pump(app, 0.6)
    report["kb_status"] = validation.lbl_status.text()
    report["kb_table"] = _table_text(validation.table)
    window.tabs.setCurrentWidget(validation)
    window.grab().save(os.path.join(OUT, "05_validation.png"))
    report["expected_status"] = END_TIME_BEFORE_WAVE_STATUS
    report["status_intact"] = all(
        text == END_TIME_BEFORE_WAVE_STATUS for text in seen.values()
    ) and report["status_after_finish"] == END_TIME_BEFORE_WAVE_STATUS
    _write(report)
    print(json.dumps({k: v for k, v in report.items() if k != "kb_table"}, default=str, indent=2))
    return 0 if report["status_intact"] else 2


def _write(report) -> None:
    with open(os.path.join(OUT, "report.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, default=str)


if __name__ == "__main__":
    raise SystemExit(main())
