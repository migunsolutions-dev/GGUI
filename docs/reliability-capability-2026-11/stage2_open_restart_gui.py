"""Open the resumed interval-12 case and select two saved times.

Does not start blastFoam. Prints the mesh the viewer actually loaded.
"""
from __future__ import annotations

import json
import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import replace

from PyQt5.QtCore import QEventLoop, QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox

from main_new import BlastFoamApp
from models_2d import CaseInputs2D
from physical_charge_geometry import physical_charge_geometry

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
CASE = os.path.join(ROOT, "hemi_interval_12_crash_repro")
DIALOGS = []


def _dialog(*args, **_kwargs):
    DIALOGS.append(" | ".join(str(arg) for arg in args[:3]))
    print("DIALOG", DIALOGS[-1][:400], flush=True)
    return QMessageBox.Ok


def _wait_seconds(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec_()


def _report(window, tag: str) -> dict:
    tab = window.tab_2d
    viewer = tab.viewer
    report = {
        "tag": tag,
        "selected_time": viewer._selected_time_label,
        "field": viewer.current_field,
        "owner_cells": viewer._last_cell_count,
        "panel_cells": tab._actual_cell_count,
        "owner_source": viewer._cell_count_source,
        "surface_cells": viewer._last_surface_cells,
        "mirrored": bool(viewer.mirrored_view),
        "mesh_lines": bool(viewer.show_mesh_lines),
        "dialogs": list(DIALOGS),
    }
    print("RESTART_GUI", json.dumps(report), flush=True)
    return report


def main() -> int:
    for name in ("information", "warning", "critical", "question", "about"):
        setattr(QMessageBox, name, staticmethod(_dialog))
    charge = physical_charge_geometry(
        replace(CaseInputs2D(), charge_shape="Hemisphere", mass_kg=1.0, rho_charge=1630.0)
    )
    extent = 4.0 * charge.radius_m
    cell = 2.0 * charge.radius_m / 10.0
    app = QApplication.instance() or QApplication(sys.argv)
    window = BlastFoamApp()
    window.base_projects_path = ROOT
    window.service.base_projects_path = ROOT
    window.setWindowTitle("GGUI — interval-12 resumed (10 µs and 20 µs)")
    window.show()
    window.raise_()
    window.activateWindow()
    tab = window.tab_2d
    window.tabs.setCurrentWidget(tab)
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
            "detonation_height": 0.0,
            "radius": extent,
            "height": extent,
            "cell_size": cell,
            "charge_seed_mode": "Manual",
            "charge_refinement_level": 4,
            "dyn_refine_max": 4,
            "buffer_layers": 5,
            "n_buffer_layers_dynamic": 2,
            "lower_refine_threshold": 0.1,
            "unrefine_threshold": 0.1,
            "refine_interval": 12,
            "unrefine_interval": 12,
            "partial_cell_initialization": False,
            "end_time_s": 2.0e-5,
            "write_interval_time": 1.0e-5,
            "bottom_boundary": "Reflecting slip wall",
            "mirrored_view": False,
            "show_mesh": True,
            "show_probes": False,
        }
    )
    tab.cmb_view_mode.setCurrentText("Computational Domain View")
    tab.chk_view_mesh.setChecked(True)
    tab.chk_view_probes.setChecked(False)
    tab.cmb_field.blockSignals(True)
    tab.cmb_field.setCurrentText("cellLevel")
    tab.cmb_field.blockSignals(False)
    radio = tab._field_radios["cellLevel"]
    radio.blockSignals(True)
    radio.setChecked(True)
    radio.blockSignals(False)
    app.processEvents()
    viewer = tab.viewer
    viewer.current_field = "cellLevel"
    viewer.show_mesh_lines = True
    viewer.mirrored_view = False
    viewer.axisymmetric_mirror = False
    viewer.set_axisymmetric_domain(extent, extent)
    viewer.set_charge_outline(
        {
            "shape": "Hemisphere",
            "height": 0.0,
            "radius": charge.radius_m,
            "length": 0.0,
            "reflecting_ground": True,
        }
    )
    viewer.load_case(CASE, charge_center=(0.0, 0.0, 0.0), cell_size=cell)
    viewer.ensure_time_catalog()
    _wait_seconds(2)

    def select(label: str) -> None:
        viewer.set_selected_time_label(label)
        _wait_seconds(6)
        window.active_case_initialized_2d = True
        tab.mark_initialized(CASE, viewer._last_cell_count)
        tab._refresh_info()
        app.processEvents()

    select("1e-05")
    _report(window, "saved-10us")
    select("2e-05")
    _report(window, "resumed-20us")
    select("1e-05")
    _report(window, "back-to-10us")
    tab.cmb_field.setCurrentText("p")
    viewer.current_field = "p"
    if "p" in tab._field_radios:
        tab._field_radios["p"].setChecked(True)
    select("2e-05")
    _report(window, "pressure-20us")
    window.active_case_dir_2d = CASE
    window.active_case_initialized_2d = True
    window.status_bar.set_status("2D resumed time 20 µs", "#2ecc71")
    app.processEvents()
    print("RESTART_GUI_READY", flush=True)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
