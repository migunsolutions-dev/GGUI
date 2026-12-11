from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QLabel

from axisymmetric_2d import DIRECT_SOURCE, DYNAMIC_MESH, FIXED_MESH, REMAP_SOURCE
from axisymmetric_viewer import AxisymmetricViewerWidget, preview_charge_markers
from dialogs import RemapFromDialog
from models_2d import SimulationState2D
from tab_2d import Tab2D, case_dir_from_picked_path, latest_case_1d_dir


class Tab2DWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tab = Tab2D()
        self.tab.show()
        self.app.processEvents()

    def tearDown(self):
        self.tab.close()

    def test_saved_custom_coefficients_return_from_the_getter(self):
        self.tab.set_case_inputs(
            {
                "material_name": "Custom",
                "material_props": {
                    "rho": 1500.0,
                    "energy": 3.5e6,
                    "A": 123456789.0,
                    "B": 23456789.0,
                    "R1": 3.2,
                    "R2": 1.3,
                    "omega": 0.27,
                },
                "rho_charge": 1500.0,
                "energy_j_per_kg": 3.5e6,
            }
        )
        loaded = self.tab.get_case_inputs()
        self.assertEqual(loaded.material_name, "Custom")
        self.assertEqual(loaded.material_props["A"], 123456789.0)
        self.assertEqual(loaded.material_props["R1"], 3.2)
        self.assertEqual(loaded.material_props["omega"], 0.27)

    def test_stop_mode_round_trip_defaults_to_end_time(self):
        self.assertTrue(self.tab.radio_stop_end.isChecked())
        self.assertFalse(self.tab.radio_stop_radius.isChecked())
        self.assertEqual(self.tab.radio_stop_radius.text(), "Terminate at outer radius")
        self.assertIn("End Time", self.tab.radio_stop_radius.toolTip())
        self.assertEqual(self.tab.get_case_inputs().stop_mode, "end_time")
        self.tab.radio_stop_radius.setChecked(True)
        self.assertEqual(self.tab.get_case_inputs().stop_mode, "terminate")
        self.tab.set_case_inputs({"stop_mode": "end_time"})
        self.assertTrue(self.tab.radio_stop_end.isChecked())
        self.assertEqual(self.tab.get_case_inputs().stop_mode, "end_time")

    def test_direct_remap_gating(self):
        self.assertTrue(self.tab.grp_charge.isEnabled())
        self.assertTrue(self.tab.spin_hob.isEnabled())
        self.assertFalse(self.tab.grp_mapping.isEnabled())
        self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
        self.app.processEvents()
        self.assertTrue(self.tab.grp_charge.isEnabled())
        self.assertTrue(self.tab.spin_hob.isEnabled())
        self.assertTrue(self.tab.grp_mapping.isEnabled())
        self.assertFalse(self.tab.grp_seed.isEnabled())
        self.assertFalse(self.tab.spin_det_height.isEnabled())
        self.assertFalse(self.tab.spin_mass.isEnabled())

    def test_remap_hob_stays_editable_and_clears_stale_enablement(self):
        self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
        self.app.processEvents()
        self.assertTrue(self.tab.spin_hob.isEnabled())
        self.tab.spin_hob.setValue(1.25)
        self.assertAlmostEqual(self.tab.get_case_inputs().height_of_burst, 1.25)

        self.tab.cmb_source.setCurrentText(DIRECT_SOURCE)
        self.app.processEvents()
        self.assertTrue(self.tab.spin_hob.isEnabled())
        self.assertTrue(self.tab.spin_det_height.isEnabled())
        self.assertTrue(self.tab.spin_mass.isEnabled())
        self.assertFalse(self.tab.grp_mapping.isEnabled())
        self.assertAlmostEqual(self.tab.get_case_inputs().height_of_burst, 1.25)

        self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
        self.app.processEvents()
        self.assertTrue(self.tab.spin_hob.isEnabled())
        self.assertFalse(self.tab.spin_det_height.isEnabled())
        self.assertTrue(self.tab.grp_mapping.isEnabled())
        self.assertAlmostEqual(self.tab.get_case_inputs().height_of_burst, 1.25)

    def test_fixed_dynamic_gating(self):
        self.tab.cmb_mesh_mode.setCurrentText(FIXED_MESH)
        self.assertFalse(self.tab.grp_seed.isEnabled())
        self.assertFalse(self.tab.grp_amr.isEnabled())
        self.tab.cmb_mesh_mode.setCurrentText(DYNAMIC_MESH)
        self.assertTrue(self.tab.grp_seed.isEnabled())
        self.assertTrue(self.tab.grp_amr.isEnabled())

    def test_sphere_cylinder_enablement(self):
        self.tab.cmb_shape.setCurrentText("Sphere")
        self.assertFalse(self.tab.spin_ld.isVisible())
        self.tab.cmb_shape.setCurrentText("Cylinder")
        self.app.processEvents()
        self.assertTrue(self.tab.spin_ld.isVisible())

    def test_shape_does_not_change_the_physical_method(self):
        self.tab.cmb_source.setCurrentText(DIRECT_SOURCE)
        self.tab.spin_density.setValue(1630.0)
        self.tab.spin_energy.setValue(4.29e6)
        self.tab.cmb_method.setCurrentText("Ideal-Gas")
        self.app.processEvents()
        self.assertTrue(self.tab.cmb_shape.isVisible())
        self.assertFalse(self.tab.spin_det_height.isVisible())
        self.tab.cmb_shape.setCurrentText("Hemisphere")
        self.tab.spin_hob.setValue(0.0)
        self.app.processEvents()
        ideal = self.tab.get_case_inputs()
        self.assertEqual(ideal.charge_shape, "Hemisphere")
        self.assertEqual(ideal.source_model, "IG_ISOTHERMAL_BURST")
        self.assertEqual(ideal.rho_charge, 1630.0)
        self.assertEqual(ideal.energy_j_per_kg, 4.29e6)
        self.tab.cmb_shape.setCurrentText("Cylinder")
        self.app.processEvents()
        self.assertTrue(self.tab.spin_ld.isVisible())
        self.assertEqual(self.tab.get_case_inputs().charge_shape, "Cylinder")
        self.assertEqual(self.tab.spin_density.value(), 1630.0)
        self.tab.cmb_method.setCurrentText("JWL")
        self.tab.cmb_shape.setCurrentText("Hemisphere")
        self.tab.cmb_mesh_mode.setCurrentText(FIXED_MESH)
        self.app.processEvents()
        self.assertTrue(self.tab.cmb_shape.isVisible())
        self.assertTrue(self.tab.spin_det_height.isVisible())
        self.assertTrue(self.tab.chk_partial.isVisible())
        self.tab.chk_partial.setChecked(True)
        saved = self.tab.get_case_inputs()
        self.assertEqual(saved.charge_shape, "Hemisphere")
        self.assertTrue(saved.partial_cell_initialization)
        self.assertEqual(saved.rho_charge, 1630.0)
        self.tab.set_case_inputs(
            {
                "charge_shape": "Hemisphere",
                "source_model": "IG_ISOTHERMAL_BURST",
                "rho_charge": 1630.0,
                "energy_j_per_kg": 4.29e6,
                "height_of_burst": 0.0,
                "mesh_mode": FIXED_MESH,
                "partial_cell_initialization": True,
            }
        )
        self.app.processEvents()
        restored = self.tab.get_case_inputs()
        self.assertEqual(self.tab.cmb_shape.currentText(), "Hemisphere")
        self.assertEqual(self.tab.cmb_method.currentText(), "Ideal-Gas")
        self.assertEqual(restored.rho_charge, 1630.0)
        self.assertEqual(restored.energy_j_per_kg, 4.29e6)
        self.assertTrue(restored.partial_cell_initialization)
        self.tab.cmb_mesh_mode.setCurrentText(DYNAMIC_MESH)
        self.app.processEvents()
        self.assertFalse(self.tab.chk_partial.isVisible())
        self.assertFalse(self.tab.get_case_inputs().partial_cell_initialization)

    def test_initialized_model_changes_stale_but_view_changes_do_not(self):
        self.tab.mark_initialized("/tmp/case", 900)
        self.tab.cmb_view_mode.setCurrentText("Computational Domain View")
        self.assertEqual(self.tab.simulation_state, SimulationState2D.INITIALIZED)
        self.tab.spin_radius.setValue(self.tab.spin_radius.value() + 0.1)
        self.assertEqual(self.tab.simulation_state, SimulationState2D.STALE)
        self.assertFalse(self.tab.btn_exact_end.isEnabled())

    def test_interruption_and_continuation_controls(self):
        self.tab.set_simulation_state(SimulationState2D.RUNNING)
        self.assertTrue(self.tab.btn_stop.isEnabled())
        self.assertFalse(self.tab.btn_exact_end.isEnabled())
        self.tab.set_simulation_state(SimulationState2D.INTERRUPTED)
        self.assertFalse(self.tab.btn_stop.isEnabled())
        self.assertTrue(self.tab.btn_exact_end.isEnabled())

    def test_exactly_one_viewport_and_approved_actions(self):
        self.assertEqual(len(self.tab.findChildren(AxisymmetricViewerWidget)), 1)
        texts = {button.text() for button in self.tab.findChildren(type(self.tab.btn_stop))}
        self.assertIn("Initialise Model", texts)
        self.assertIn("exact END", texts)
        self.assertIn("Interrupt", texts)
        for forbidden in ("Exec 1", "Exec 10", "Exec 100", "Exec 1000", "Run / Resume"):
            self.assertNotIn(forbidden, texts)

    def test_info_preinit_uses_compact_planned_rows(self):
        rows = {
            label.text().rstrip(":"): value.text()
            for label, value in self.tab._info_row_widgets.values()
            if not label.isHidden()
        }
        self.assertEqual(
            list(rows), ["Base Cell", "Finest Cell", "Charge Radius", "Charge Res."]
        )
        self.assertNotIn("Total Cells", rows)

    def test_remap_edit_replaces_path_and_browse(self):
        self.assertFalse(hasattr(self.tab, "btn_browse_source_case"))
        self.assertEqual(self.tab.btn_edit_remap.text(), "Edit...")
        self.assertFalse(self.tab.btn_edit_remap.isEnabled())
        self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
        self.app.processEvents()
        self.assertTrue(self.tab.btn_edit_remap.isEnabled())

    def test_advanced_remap_rows_are_hidden_and_time_is_always_latest(self):
        hidden_labels = {
            "Source time:",
            "Specific time:",
            "Source resolution:",
            (
                "Radial mapping about the target charge centre [0, HOB, 0] is not conservative; "
                "cells sample the 1D spherical profile by distance from that centre."
            ),
        }
        labels = {
            label.text(): label
            for label in self.tab.grp_mapping.findChildren(QLabel)
            if label.text() in hidden_labels
        }
        self.assertEqual(set(labels), hidden_labels)
        self.assertTrue(all(label.isHidden() for label in labels.values()))
        self.assertNotIn(
            "Mapped radius:",
            [label.text() for label in self.tab.grp_mapping.findChildren(QLabel)],
        )
        self.assertFalse(hasattr(self.tab, "spin_mapped_radius"))
        self.assertTrue(self.tab.cmb_source_time_mode.isHidden())
        self.assertTrue(self.tab.txt_source_time.isHidden())
        form = self.tab.grp_mapping.layout()
        self.assertTrue(form.formAlignment() & Qt.AlignVCenter)
        self.assertEqual(self.tab.grp_mapping.minimumHeight(), 0)

        self.tab.set_case_inputs(
            {
                "initialization_source": REMAP_SOURCE,
                "mapping": {
                    "case_path": "source-case",
                    "time_mode": "specific",
                    "specific_time": "0.25",
                },
            }
        )
        mapping = self.tab.get_case_inputs().mapping
        self.assertEqual(mapping.time_mode, "latest")
        self.assertEqual(mapping.specific_time, "")

    def test_remap_from_dialog_matches_requested_choices(self):
        dialog = RemapFromDialog(None, current_kind=RemapFromDialog.CURRENT_1D, has_current_1d=True)
        self.assertEqual(dialog.rad_current_1d.text(), "Current 1D model")
        self.assertEqual(dialog.rad_file_1d.text(), "1D results file")
        self.assertEqual(dialog.rad_file_2d.text(), "2D results file")
        self.assertTrue(dialog.rad_file_1d.isEnabled())
        self.assertTrue(dialog.rad_file_2d.isEnabled())
        self.assertTrue(dialog.rad_current_1d.isChecked())
        self.assertEqual(dialog.selected_kind(), RemapFromDialog.CURRENT_1D)
        dialog.rad_file_2d.setChecked(True)
        self.assertEqual(dialog.selected_kind(), RemapFromDialog.FILE_2D)
        dialog.close()

    def test_edit_remap_current_1d_keeps_last_run(self):
        with tempfile.TemporaryDirectory() as td:
            latest = os.path.join(td, "Case_1D_20260821_185000")
            os.mkdir(latest)
            self.tab.set_source_cases_root(td)
            self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
            self.tab._apply_remap_from_choice(RemapFromDialog.CURRENT_1D)
            self.assertEqual(
                os.path.normpath(self.tab.get_case_inputs().mapping.case_path),
                os.path.normpath(latest),
            )
            self.assertEqual(self.tab.txt_source_case.text(), "Current 1D model")

    def test_edit_remap_imports_other_1d_results_file(self):
        with tempfile.TemporaryDirectory() as td:
            latest = os.path.join(td, "Case_1D_20260821_185000")
            picked = os.path.join(td, "Case_1D_other")
            os.mkdir(latest)
            os.makedirs(os.path.join(picked, "system"))
            foam = os.path.join(picked, "case.foam")
            with open(foam, "w", encoding="utf-8") as handle:
                handle.write("")
            self.tab.set_source_cases_root(td)
            self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
            with mock.patch(
                "tab_2d.QFileDialog.getOpenFileName",
                return_value=(foam, "OpenFOAM (case.foam)"),
            ) as picker:
                self.tab._apply_remap_from_choice(RemapFromDialog.FILE_1D)
            picker.assert_called_once()
            self.assertEqual(
                os.path.normpath(self.tab.get_case_inputs().mapping.case_path),
                os.path.normpath(picked),
            )
            self.tab.set_last_1d_case(latest)
            self.assertEqual(
                os.path.normpath(self.tab.get_case_inputs().mapping.case_path),
                os.path.normpath(picked),
            )

    def test_selecting_from_1d_uses_latest_case_from_current_session(self):
        with tempfile.TemporaryDirectory() as td:
            imported = os.path.join(td, "Case_1D_imported")
            current = os.path.join(td, "Case_1D_current_session")
            os.mkdir(imported)
            os.mkdir(current)
            self.tab._set_remap_case_path(imported, from_last_1d=False)
            self.tab.set_last_1d_case(current)
            self.assertEqual(
                os.path.normpath(self.tab.get_case_inputs().mapping.case_path),
                os.path.normpath(imported),
            )

            self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
            self.app.processEvents()

            self.assertEqual(
                os.path.normpath(self.tab.get_case_inputs().mapping.case_path),
                os.path.normpath(current),
            )
            self.assertEqual(self.tab.cmb_source_time_mode.currentText(), "latest")
            self.assertEqual(self.tab.txt_source_case.text(), "Current 1D model")

    def test_edit_remap_imports_2d_results_file(self):
        with tempfile.TemporaryDirectory() as td:
            latest = os.path.join(td, "Case_1D_20260821_185000")
            picked = os.path.join(td, "Case_2D_other")
            os.mkdir(latest)
            os.makedirs(os.path.join(picked, "system"))
            foam = os.path.join(picked, "case.foam")
            with open(foam, "w", encoding="utf-8") as handle:
                handle.write("")
            self.tab.set_source_cases_root(td)
            self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
            with mock.patch(
                "tab_2d.QFileDialog.getOpenFileName",
                return_value=(foam, "OpenFOAM (case.foam)"),
            ):
                self.tab._apply_remap_from_choice(RemapFromDialog.FILE_2D)
            self.assertEqual(
                os.path.normpath(self.tab.get_case_inputs().mapping.case_path),
                os.path.normpath(picked),
            )
            self.assertEqual(self.tab._remap_kind, RemapFromDialog.FILE_2D)

    def test_case_dir_from_picked_foam_file(self):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "system"))
            foam = os.path.join(td, "case.foam")
            with open(foam, "w", encoding="utf-8") as handle:
                handle.write("")
            self.assertEqual(
                os.path.normpath(case_dir_from_picked_path(foam)),
                os.path.normpath(td),
            )

    def test_remap_defaults_to_latest_1d_case(self):
        with tempfile.TemporaryDirectory() as td:
            older = os.path.join(td, "Case_1D_20260101_000000")
            newer = os.path.join(td, "Case_1D_20260821_185000")
            os.mkdir(older)
            os.mkdir(newer)
            os.mkdir(os.path.join(td, "Case_2D_ignore"))
            self.assertEqual(
                os.path.normpath(latest_case_1d_dir(td)),
                os.path.normpath(newer),
            )
            self.tab.set_source_cases_root(td)
            self.assertEqual(
                os.path.normpath(self.tab.get_case_inputs().mapping.case_path),
                os.path.normpath(newer),
            )
            self.assertEqual(self.tab.txt_source_case.text(), "Current 1D model")

    def test_remap_preview_shows_one_target_hob_marker(self):
        self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
        self.tab.spin_det_height.setValue(0.1)
        self.tab.spin_hob.setValue(1.25)
        self.app.processEvents()
        preview = self.tab.viewer._last_preview_data
        self.assertIsNotNone(preview)
        charge = preview[2]
        self.assertTrue(charge.get("remap"))
        markers = preview_charge_markers(charge)
        self.assertEqual(markers, [(0.0, 1.25)])
        self.assertNotAlmostEqual(float(charge.get("detonation_height")), 1.25)

    def test_reinitialize_clears_stale_preview_markers(self):
        self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
        self.tab.spin_hob.setValue(0.5)
        self.tab.spin_det_height.setValue(0.1)
        self.app.processEvents()
        self.assertIsNotNone(self.tab.viewer._last_preview_data)
        self.tab.spin_hob.setValue(1.25)
        self.app.processEvents()
        stale = self.tab.viewer._last_preview_data
        self.assertAlmostEqual(stale[2]["height"], 1.25)
        self.assertEqual(preview_charge_markers(stale[2]), [(0.0, 1.25)])
        self.tab.viewer.load_case(
            tempfile.gettempdir(),
            charge_center=(0.0, 1.25, 0.0),
        )
        self.assertIsNone(self.tab.viewer._last_preview_data)
        self.assertEqual(self.tab.viewer._charge_center, (0.0, 1.25, 0.0))
        self.assertTrue(self.tab.viewer.is_simulating)

    def test_remap_status_visible_for_from_1d_not_hidden_advanced_row(self):
        self.assertTrue(self.tab.lbl_remap_status.isHidden())
        self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
        self.app.processEvents()
        self.assertFalse(self.tab.lbl_remap_status.isHidden())
        text = self.tab.lbl_remap_status.text().lower()
        self.assertTrue("missing" in text or "unavailable" in text or "no 1d" in text)

    def test_remap_status_reports_snapshot_from_last_solver_state(self):
        import numpy as np

        from completion_1d import (
            RUN_MODE_TERMINATE,
            STOP_REASON_WAVE_RADIUS_REACHED,
            CompletionRecord,
            write_completion_record,
        )
        from remap_snapshot_1d import write_snapshot

        with tempfile.TemporaryDirectory() as td:
            n = 8
            write_completion_record(
                td,
                CompletionRecord(
                    mode=RUN_MODE_TERMINATE,
                    stop_reason=STOP_REASON_WAVE_RADIUS_REACHED,
                    wave_radius_reached=True,
                    final_solver_time_s=0.000639296,
                    requested_stop_radius_m=0.8,
                ),
            )
            write_snapshot(
                td,
                {
                    "r": np.linspace(0.0, 1.0, n),
                    "p": np.full(n, 2.0e5),
                    "T": np.full(n, 300.0),
                    "U_mag": np.linspace(0.0, 100.0, n),
                    "rho.air": np.zeros(n),
                    "rho.c4": np.zeros(n),
                    "alpha.c4": np.zeros(n),
                },
                physical_time=0.000639296,
            )
            self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
            self.tab._set_remap_case_path(td, from_last_1d=False)
            self.app.processEvents()
            text = self.tab.lbl_remap_status.text().lower()
            self.assertIn("snapshot", text)
            self.assertIn("last solver state", text)
            self.assertIn("0.000639296", self.tab.lbl_remap_status.text())

    def test_mapped_radius_control_is_absent_for_from_1d(self):
        self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
        self.app.processEvents()
        labels = [label.text() for label in self.tab.grp_mapping.findChildren(QLabel)]
        self.assertNotIn("Mapped radius:", labels)
        self.assertIn("Transfer extent:", labels)
        self.assertFalse(hasattr(self.tab, "spin_mapped_radius"))
        self.assertTrue(hasattr(self.tab, "lbl_transfer_extent"))
        self.assertTrue(self.tab.grp_mapping.isEnabled())

    def test_remap_no_source_does_not_invent_a_mapped_radius(self):
        import numpy as np

        from completion_1d import RUN_MODE_TERMINATE, CompletionRecord, write_completion_record
        from remap_snapshot_1d import write_snapshot

        with tempfile.TemporaryDirectory() as td:
            write_completion_record(
                td,
                CompletionRecord(
                    mode=RUN_MODE_TERMINATE,
                    remap_for_2d=False,
                    requested_stop_radius_m=1.5,
                    configured_domain_radius_m=1.5,
                ),
            )
            write_snapshot(
                td,
                {
                    "r": np.linspace(0.0, 1.65, 8),
                    "p": np.full(8, 2.0e5),
                    "T": np.full(8, 300.0),
                    "U_mag": np.linspace(0.0, 100.0, 8),
                    "rho.air": np.zeros(8),
                    "rho.c4": np.zeros(8),
                    "alpha.c4": np.zeros(8),
                },
                physical_time=0.0010659,
            )
            self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
            self.tab.set_case_inputs(
                {
                    "initialization_source": REMAP_SOURCE,
                    "mapping": {"case_path": td, "mapped_radius": 0.5},
                }
            )
            self.app.processEvents()
            self.assertAlmostEqual(self.tab.get_case_inputs().mapping.mapped_radius, 1.5)
            text = self.tab.lbl_remap_status.text()
            self.assertIn("1.5", text)
            self.assertIn("source 1d domain", text.lower())
            self.assertNotIn("valid 1D remap is required", text)
            self.assertIn("1.5 m (source 1D domain, read-only)", self.tab.lbl_transfer_extent.text())

    def test_declared_remap_radius_supplies_mapped_radius(self):
        from remap_handoff_1d import write_handoff_metadata

        with tempfile.TemporaryDirectory() as td:
            write_handoff_metadata(td, {"remap_radius_m": 0.6, "handoff_radius_m": 0.5})
            self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
            self.tab.set_case_inputs(
                {
                    "initialization_source": REMAP_SOURCE,
                    "mapping": {"case_path": td, "mapped_radius": 0.2},
                }
            )
            self.app.processEvents()
            self.assertAlmostEqual(self.tab.get_case_inputs().mapping.mapped_radius, 0.6)
            self.assertIn("0.6", self.tab.lbl_transfer_extent.text())
            self.assertIn("0.6", self.tab.lbl_remap_status.text())

    def test_transfer_extent_follows_source_and_survives_reopen(self):
        import json

        with tempfile.TemporaryDirectory() as td:
            src_a = os.path.join(td, "a")
            src_b = os.path.join(td, "b")
            os.makedirs(src_a)
            os.makedirs(src_b)
            with open(os.path.join(src_a, "case_1d.json"), "w", encoding="utf-8") as handle:
                json.dump({"radius": 1.5}, handle)
            with open(os.path.join(src_b, "case_1d.json"), "w", encoding="utf-8") as handle:
                json.dump({"radius": 0.8}, handle)
            self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
            self.tab.set_case_inputs(
                {
                    "initialization_source": REMAP_SOURCE,
                    "mapping": {"case_path": src_a, "mapped_radius": 0.2},
                }
            )
            self.app.processEvents()
            self.assertAlmostEqual(self.tab.get_case_inputs().mapping.mapped_radius, 1.5)
            self.assertIn("1.5", self.tab.lbl_transfer_extent.text())
            saved = {
                "initialization_source": REMAP_SOURCE,
                "mapping": {
                    "case_path": src_a,
                    "mapped_radius": self.tab.get_case_inputs().mapping.mapped_radius,
                },
            }
            self.tab.set_case_inputs(
                {
                    "initialization_source": REMAP_SOURCE,
                    "mapping": {"case_path": src_b, "mapped_radius": 9.9},
                }
            )
            self.app.processEvents()
            self.assertAlmostEqual(self.tab.get_case_inputs().mapping.mapped_radius, 0.8)
            self.assertIn("0.8", self.tab.lbl_transfer_extent.text())
            self.tab.set_case_inputs(saved)
            self.app.processEvents()
            self.assertAlmostEqual(self.tab.get_case_inputs().mapping.mapped_radius, 1.5)
            self.assertIn("1.5", self.tab.lbl_transfer_extent.text())

    def test_missing_source_domain_asks_for_clarification(self):
        with tempfile.TemporaryDirectory() as td:
            self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
            self.tab.set_case_inputs(
                {
                    "initialization_source": REMAP_SOURCE,
                    "mapping": {"case_path": td, "mapped_radius": 0.5},
                }
            )
            self.app.processEvents()
            self.assertEqual(self.tab.get_case_inputs().mapping.mapped_radius, 0.0)
            self.assertIn("unavailable", self.tab.lbl_transfer_extent.text().lower())
            self.assertIn(
                "missing",
                (self.tab.lbl_remap_status.text() + self.tab.lbl_transfer_extent.text()).lower(),
            )


if __name__ == "__main__":
    unittest.main()
