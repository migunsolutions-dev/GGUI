"""Shown-window check that the seeded JWL notice uses the measured mass."""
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

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage1_verify"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live-gui")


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
    tab.cmb_source.setCurrentText("Direct Charge")
    tab.cmb_mesh_mode.setCurrentText("Dynamic Mesh (AMR)")
    tab.cmb_method.setCurrentText("JWL")
    tab.cmb_shape.setCurrentText("Sphere")
    tab.spin_radius.setValue(0.18)
    tab.spin_height.setValue(0.24)
    tab.spin_cell.setValue(0.015)
    tab.spin_hob.setValue(0.12)
    tab.spin_det_height.setValue(0.12)
    tab.spin_mass.setValue(1.0)
    tab.spin_density.setValue(1630.0)
    tab.cmb_seed_mode.setCurrentText("Manual")
    tab.spin_seed_level.setValue(1)
    tab.chk_partial.setChecked(False)
    for _ in range(8):
        app.processEvents()
    window.on_initialize_model_2d(tab.get_case_inputs())
    _wait(
        app,
        240,
        lambda: (not window._prep_is_active())
        and tab.simulation_state != SimulationState2D.INITIALIZING,
    )
    notice = tab.lbl_charge_representation.text()
    case = window.active_case_dir_2d or ""
    measured = None
    if case and os.path.isfile(os.path.join(case, "case_2d.json")):
        with open(os.path.join(case, "case_2d.json"), encoding="utf-8") as handle:
            measured = json.load(handle).get("charge_mass_measured")
    window.tabs.setCurrentWidget(window.tab_time_history)
    app.processEvents()
    history = window.status_bar.lbl_status.text()
    window.tabs.setCurrentWidget(tab)
    window.grab().save(os.path.join(OUT, "17_seeded_jwl_mass.png"))
    print(json.dumps({
        "state": tab.simulation_state.value,
        "notice": notice,
        "history_status": history,
        "represented_mass_kg": None if not measured else measured.get("represented_mass_kg"),
        "base_mesh_mass_kg": None if not measured else measured.get("base_mesh_represented_mass_kg"),
        "density_matches": None if not measured else measured.get("density_matches_prescribed"),
        "discrepancy": None if not measured else measured.get("mass_discrepancy"),
    }, indent=2))
    return 0 if "After initialization" in notice and measured and measured.get("density_matches_prescribed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
