"""Open the initialized inspection case in the visible GGUI window.

Does not start blastFoam.
"""
from __future__ import annotations

import json
import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtWidgets import QApplication, QMessageBox

from main_new import BlastFoamApp
from models_2d import SimulationState2D
from physical_charge_geometry import physical_charge_geometry
from models_2d import CaseInputs2D
from dataclasses import replace

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
CASE = os.path.join(ROOT, "hemi_ref_L4_inspect")
DIALOGS = []


def _dialog(*args, **_kwargs):
    DIALOGS.append(" | ".join(str(arg) for arg in args[:3]))
    print("DIALOG", DIALOGS[-1][:400], flush=True)
    return QMessageBox.Ok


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
    window.setWindowTitle("GGUI — hemi_ref_L4_inspect (initialized, not run)")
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
            "partial_cell_initialization": False,
            "end_time_s": 1.0e-4,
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
    inputs = tab.get_case_inputs()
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
    for _ in range(400):
        app.processEvents()
        if viewer._last_surface_cells:
            break
    window.active_case_dir_2d = CASE
    window.active_case_initialized_2d = True
    window._record_case_initialized("2D", CASE, inputs)
    tab.mark_initialized(CASE, viewer._last_cell_count)
    window.status_bar.set_status("2D Initialized", "#2ecc71")
    app.processEvents()
    report = {
        "case": CASE,
        "status": window.status_bar.lbl_status.text(),
        "state": tab.simulation_state.value,
        "shape": inputs.charge_shape,
        "mass_kg": inputs.mass_kg,
        "density": inputs.rho_charge,
        "radius_m": inputs.radius,
        "height_m": inputs.height,
        "cell_m": inputs.cell_size,
        "detonation_height_m": inputs.detonation_height,
        "seed_mode": inputs.charge_seed_mode,
        "startup_level": inputs.charge_refinement_level,
        "runtime_level": inputs.dyn_refine_max,
        "startup_buffer": inputs.buffer_layers,
        "runtime_buffer": inputs.n_buffer_layers_dynamic,
        "partial_cell": inputs.partial_cell_initialization,
        "mirrored": viewer.mirrored_view,
        "field": viewer.current_field,
        "mesh_lines": viewer.show_mesh_lines,
        "owner_cells": viewer._last_cell_count,
        "owner_source": viewer._cell_count_source,
        "surface_cells": viewer._last_surface_cells,
        "edge_count": viewer._last_edge_count,
        "selected_time": viewer.selected_time_label,
        "dialogs": DIALOGS,
    }
    print("INSPECT_READY", json.dumps(report), flush=True)
    window.show()
    window.raise_()
    window.activateWindow()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
