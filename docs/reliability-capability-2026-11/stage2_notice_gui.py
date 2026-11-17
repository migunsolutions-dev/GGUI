"""Show the 2D info panel after settings changes, initialization, and reopen."""
from __future__ import annotations

import json
import os
import sys
import tempfile

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtCore import QEventLoop, QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox

from main_new import BlastFoamApp

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
SAVED = os.path.join(ROOT, "hemi_keep_seed")
REOPEN = os.path.join(ROOT, "hemi_base_eq_d")
PROJECTS = tempfile.mkdtemp(prefix="ggui_notice_")
_DIAGNOSTIC = (
    "Charge density stays",
    "Requested mass",
    "base mesh",
    "divided by 36",
    "Startup refinement",
    "density-gradient",
    "Begin unrefine",
)


def _wait(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec_()


def _notice(tab) -> dict:
    label = tab.lbl_charge_representation
    warning = tab.lbl_info_warning
    return {
        "notice_text": label.text(),
        "notice_visible": label.isVisible(),
        "notice_h": label.height(),
        "notice_min": label.minimumHeight(),
        "notice_max": label.maximumHeight(),
        "warning_text": warning.text(),
        "warning_visible": warning.isVisible(),
        "info_h": tab.info_body.height(),
        "info_min": tab.info_frame.minimumHeight(),
        "state": tab.simulation_state.value,
        "diagnostic_on_screen": any(
            phrase in f"{label.text()}\n{warning.text()}" for phrase in _DIAGNOSTIC
        ),
    }


def main() -> int:
    dialogs = []

    def _dialog(*args, **_kwargs):
        dialogs.append(" | ".join(str(arg) for arg in args[:3]))
        print("DIALOG", dialogs[-1][:300], flush=True)
        return QMessageBox.Ok

    for name in ("information", "warning", "critical", "question", "about"):
        setattr(QMessageBox, name, staticmethod(_dialog))
    app = QApplication.instance() or QApplication(sys.argv)
    window = BlastFoamApp()
    window.base_projects_path = PROJECTS
    window.service.base_projects_path = PROJECTS
    print("PROJECTS", PROJECTS, flush=True)
    window.setWindowTitle("GGUI — charge notice removed")
    window.show()
    window.tabs.setCurrentWidget(window.tab_2d)
    tab = window.tab_2d
    tab.set_case_inputs(
        {
            "initialization_source": "Direct Charge",
            "source_model": "JWL_DETONATION",
            "charge_shape": "Hemisphere",
            "mesh_mode": "Dynamic Mesh (AMR)",
            "material_name": "TNT",
            "mass_kg": 1.0,
            "rho_charge": 1630.0,
            "energy_j_per_kg": 4.29e6,
            "height_of_burst": 0.0,
            "charge_seed_mode": "Manual",
            "charge_refinement_level": 4,
            "dyn_refine_max": 4,
            "partial_cell_initialization": False,
            "mirrored_view": False,
        }
    )
    tab._refresh_derived()
    app.processEvents()
    print("AFTER_SETTINGS", json.dumps(_notice(tab)), flush=True)
    print("PAUSE_SETTINGS", flush=True)
    _wait(20.0)
    tab.spin_mass.setValue(2.0)
    tab.spin_cell.setValue(0.02)
    tab._refresh_derived()
    app.processEvents()
    print("AFTER_EDIT", json.dumps(_notice(tab)), flush=True)
    tab.spin_mass.setValue(1.0)
    tab.mark_initialized(SAVED, actual_cells=73618, charge_cells=5045)
    app.processEvents()
    print("AFTER_INIT", json.dumps(_notice(tab)), flush=True)
    print("PAUSE_INIT", flush=True)
    _wait(20.0)
    tab.spin_unrefine_threshold.setValue(0.2)
    tab._refresh_derived()
    app.processEvents()
    print("AFTER_INIT_EDIT", json.dumps(_notice(tab)), flush=True)
    window._force_sync_prep = True
    window._show_load_summary_dialog_2d = lambda _state: None
    kind = window.open_openfoam_case_path(REOPEN)
    _wait(1.0)
    print("AFTER_REOPEN", json.dumps({"kind": kind, **_notice(tab), "dialogs": dialogs}), flush=True)
    print("PAUSE_REOPEN", flush=True)
    _wait(8.0)
    print("NOTICE_GUI_READY", flush=True)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
