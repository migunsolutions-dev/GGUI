"""Shown-window check of the fixed-mesh partial-cell option. Initialization only."""
from __future__ import annotations

import json
import os
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import QApplication, QMessageBox

from main_new import BlastFoamApp
from material_catalog import MATERIALS
from models_2d import SimulationState2D
from remap_snapshot_1d import _parse_internal_field

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage1_verify"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live-gui")


def _dialog(*_args, **_kwargs):
    print("DIALOG", [str(arg)[:180] for arg in _args[:2]])
    return QMessageBox.Ok


def main():
    os.makedirs(ROOT, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    for name in ("information", "warning", "critical", "question", "about"):
        setattr(QMessageBox, name, staticmethod(_dialog))
    app = QApplication.instance() or QApplication([])
    window = BlastFoamApp()
    window.base_projects_path = ROOT
    window.resize(1440, 900)
    window.show()
    tab = window.tab_2d
    window.tabs.setCurrentWidget(tab)
    tab.cmb_source.setCurrentText("Direct Charge")
    tab.cmb_mesh_mode.setCurrentText("Fixed Mesh")
    tab.cmb_method.setCurrentText("Ideal-Gas")
    tab.spin_radius.setValue(0.18)
    tab.spin_height.setValue(0.24)
    tab.spin_cell.setValue(0.015)
    tab.spin_hob.setValue(0.12)
    tab.spin_mass.setValue(1.0)
    tab.spin_density.setValue(1630.0)
    tab.chk_partial.setChecked(True)
    for _ in range(10):
        app.processEvents()
    report = {
        "notice": tab.lbl_charge_representation.text(),
        "density_spin": tab.spin_density.value(),
        "catalog": MATERIALS["TNT"]["rho"],
        "flag": tab.get_case_inputs().partial_cell_initialization,
    }
    window.grab().save(os.path.join(OUT, "08_partial_before_init.png"))
    window.on_initialize_model_2d(tab.get_case_inputs())
    end = time.time() + 180
    while time.time() < end:
        app.processEvents()
        if (not window._prep_is_active()) and tab.simulation_state != SimulationState2D.INITIALIZING:
            break
        time.sleep(0.05)
    case = window.active_case_dir_2d or ""
    report["state"] = tab.simulation_state.value
    report["case"] = case
    if case:
        with open(os.path.join(case, "case_2d.json"), encoding="utf-8") as handle:
            meta = json.load(handle)
        report["recorded"] = meta.get("charge_initialization")
        rho, _uniform = _parse_internal_field(os.path.join(case, "0", "rho"))
        report["rho_min"] = float(min(rho))
        report["rho_max"] = float(max(rho))
        report["rho_between"] = int(sum(1 for value in rho if 2.0 < float(value) < 1629.0))
    window.grab().save(os.path.join(OUT, "09_partial_after_init.png"))
    print(json.dumps(report, indent=2, default=str))
    return 0 if report.get("rho_max") == 1630.0 and report.get("rho_between", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
