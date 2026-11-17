"""Live partial-cell JWL, then a seeded JWL mass measurement, on a shown window."""
from __future__ import annotations

import json
import os
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import QApplication, QMessageBox

from main_new import BlastFoamApp
from models_2d import SimulationState2D
from remap_snapshot_1d import _parse_internal_field

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage1_verify"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live-gui")
PROJECT = os.path.join(OUT, "partial_jwl.ggui.json")


def _dialog(*args, **_kwargs):
    print("DIALOG", [str(arg)[:160] for arg in args[:2]])
    return QMessageBox.Ok


def _wait(app, seconds, until=None):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.05)
    return False


def _field(path):
    array, uniform = _parse_internal_field(path, is_vector=False)
    if array is not None:
        return [float(value) for value in array]
    if uniform is None:
        return []
    return [float(uniform)]


def _setup(tab):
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
    tab.spin_energy.setValue(4.29e6)
    tab.spin_end_time.setValue(2.0e-5)
    tab.spin_cores.setValue(1)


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
    tab = window.tab_2d
    window.tabs.setCurrentWidget(tab)
    _setup(tab)
    tab.chk_partial.setChecked(True)
    for _ in range(8):
        app.processEvents()
    report = {
        "notice_before": tab.lbl_charge_representation.text(),
        "flag_before": tab.get_case_inputs().partial_cell_initialization,
    }
    window.grab().save(os.path.join(OUT, "14_partial_jwl_before.png"))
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
    if case:
        with open(os.path.join(case, "case_2d.json"), encoding="utf-8") as handle:
            meta = json.load(handle)
        report["recorded_method"] = (meta.get("charge_initialization") or {}).get("method")
        report["recorded_mass"] = (meta.get("charge_initialization") or {}).get(
            "represented_mass_kg"
        )
        alpha = _field(os.path.join(case, "0", "alpha.c4"))
        rho = _field(os.path.join(case, "0", "rho.c4"))
        report["alpha_min"] = min(alpha) if alpha else None
        report["alpha_max"] = max(alpha) if alpha else None
        report["alpha_between"] = sum(1 for value in alpha if 1.0e-8 < value < 1.0 - 1.0e-8)
        report["rho_min"] = min(rho) if rho else None
        report["rho_max"] = max(rho) if rho else None
    window.run_2d_process_exact_end()
    _wait(app, 120, lambda: window.runner is None or not window.runner.isRunning())
    report["status_after_run"] = window.status_bar.lbl_status.text()
    log_path = os.path.join(case, "log.blastFoam") if case else ""
    if log_path and os.path.isfile(log_path):
        log = open(log_path, encoding="utf-8", errors="replace").read()
        report["run_reached_end"] = "\nEnd\n" in log or log.rstrip().endswith("End")
        report["foam_fatal"] = "FOAM FATAL" in log
    window.grab().save(os.path.join(OUT, "15_partial_jwl_after_run.png"))

    saved = window._save_project_to(PROJECT)
    report["saved"] = bool(saved)
    tab.cmb_mesh_mode.setCurrentText("Dynamic Mesh (AMR)")
    for _ in range(4):
        app.processEvents()
    report["flag_on_amr"] = tab.chk_partial.isChecked()
    report["inputs_on_amr"] = tab.get_case_inputs().partial_cell_initialization
    tab.cmb_source.setCurrentText("From 1D")
    for _ in range(4):
        app.processEvents()
    report["flag_on_remap"] = tab.chk_partial.isChecked()
    report["inputs_on_remap"] = tab.get_case_inputs().partial_cell_initialization
    from project_io import apply_project_payload, read_project

    apply_project_payload(
        window.tab_3d,
        window.probes_model,
        read_project(PROJECT),
        window.tab_2d,
        window.tab_1d,
    )
    for _ in range(8):
        app.processEvents()
    report["flag_after_reload"] = tab.chk_partial.isChecked()
    report["inputs_after_reload"] = tab.get_case_inputs().partial_cell_initialization
    report["mesh_after_reload"] = tab.cmb_mesh_mode.currentText()
    tab.cmb_mesh_mode.setCurrentText("Dynamic Mesh (AMR)")
    for _ in range(4):
        app.processEvents()
    tab.cmb_mesh_mode.setCurrentText("Fixed Mesh")
    for _ in range(4):
        app.processEvents()
    report["flag_after_round_trip"] = tab.chk_partial.isChecked()
    report["inputs_after_round_trip"] = tab.get_case_inputs().partial_cell_initialization
    window.grab().save(os.path.join(OUT, "16_partial_jwl_reload.png"))

    # Seeded JWL is a separate initialization. Partial-cell stays off.
    _setup(tab)
    tab.cmb_mesh_mode.setCurrentText("Dynamic Mesh (AMR)")
    tab.cmb_seed_mode.setCurrentText("Manual")
    tab.spin_seed_level.setValue(1)
    tab.chk_partial.setChecked(False)
    tab.spin_end_time.setValue(1.0e-4)
    for _ in range(6):
        app.processEvents()
    report["seed_flag"] = tab.get_case_inputs().partial_cell_initialization
    window.on_initialize_model_2d(tab.get_case_inputs())
    _wait(
        app,
        300,
        lambda: (not window._prep_is_active())
        and tab.simulation_state != SimulationState2D.INITIALIZING,
    )
    report["seed_state"] = tab.simulation_state.value
    report["seed_notice"] = tab.lbl_charge_representation.text()
    seed_case = window.active_case_dir_2d or ""
    report["seed_case"] = seed_case
    if seed_case and os.path.isfile(os.path.join(seed_case, "case_2d.json")):
        with open(os.path.join(seed_case, "case_2d.json"), encoding="utf-8") as handle:
            seed_meta = json.load(handle)
        report["seed_measured"] = seed_meta.get("charge_mass_measured")
    window.tabs.setCurrentWidget(window.tab_time_history)
    app.processEvents()
    report["history_status"] = window.status_bar.lbl_status.text()
    window.tabs.setCurrentWidget(tab)
    window.grab().save(os.path.join(OUT, "17_seeded_jwl_mass.png"))
    print(json.dumps(report, indent=2, default=str))
    ok = (
        report.get("alpha_between", 0) > 0
        and report.get("rho_max") == 1630.0
        and report.get("rho_min") == 1630.0
        and report.get("recorded_method") == "partial-cell"
        and report.get("flag_on_amr") is False
        and report.get("inputs_on_amr") is False
        and report.get("flag_on_remap") is False
        and report.get("inputs_after_reload") is True
        and report.get("inputs_after_round_trip") is False
        and "After initialization" in report.get("seed_notice", "")
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
