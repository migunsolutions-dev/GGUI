"""State-driven engineering rows in the Cylindrical–2D Info panel."""
from __future__ import annotations

import math
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")

from PyQt5.QtWidgets import QApplication, QScrollArea

from axisymmetric_2d import DIRECT_SOURCE, DYNAMIC_MESH, FIXED_MESH, REMAP_SOURCE
from external_case_workflow_2d import count_initialized_charge_cells
from models_2d import SimulationState2D
from tab_2d import Tab2D


class Tab2DInfoPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tab = Tab2D()
        self.tab.show()
        self.app.processEvents()

    def tearDown(self):
        self.tab.close()

    def _assert_charge_notice_hidden(self):
        label = self.tab.lbl_charge_representation
        self.assertEqual(label.text(), "")
        self.assertTrue(label.isHidden())
        self.assertEqual(label.minimumHeight(), 0)
        self.assertEqual(label.maximumHeight(), 0)
        self.assertNotIn("Charge density stays", label.text())

    def _visible(self):
        return {
            label.text().rstrip(":"): value.text()
            for label, value in self.tab._info_row_widgets.values()
            if not label.isHidden()
        }

    def _set_fixed_direct_fixture(self):
        self.tab.cmb_source.setCurrentText(DIRECT_SOURCE)
        self.tab.cmb_mesh_mode.setCurrentText(FIXED_MESH)
        self.tab.spin_radius.setValue(0.1)
        self.tab.spin_height.setValue(0.1)
        self.tab.spin_cell.setValue(0.01)
        self.tab.spin_hob.setValue(0.025)
        self.tab.spin_density.setValue(1630.0)
        radius = 0.025
        mass = 1630.0 * (4.0 / 3.0) * math.pi * radius**3
        self.tab.spin_mass.setValue(mass)
        self.tab._refresh_derived()

    def test_fixed_direct_has_five_exact_rows(self):
        self._set_fixed_direct_fixture()
        rows = self._visible()
        self.assertEqual(
            list(rows),
            [
                "Method",
                "Radius Cells",
                "Height Cells",
                "Charge Radius",
                "Charge Cells",
                "Total Cells",
            ],
        )
        self.assertEqual(rows["Radius Cells"], "10")
        self.assertEqual(rows["Height Cells"], "10")
        self.assertEqual(rows["Charge Radius"], "0.02500 m")
        self.assertEqual(rows["Charge Cells"], "8")
        self.assertEqual(rows["Total Cells"], "100")

    def test_dynamic_direct_before_initialise_has_only_planned_rows(self):
        self.tab.cmb_source.setCurrentText(DIRECT_SOURCE)
        self.tab.cmb_mesh_mode.setCurrentText(DYNAMIC_MESH)
        self.tab._refresh_derived()
        rows = self._visible()
        self.assertEqual(
            list(rows),
            ["Method", "Base Cell", "Finest Cell", "Charge Radius", "Charge Res."],
        )
        self.assertNotIn("Charge Cells", rows)
        self.assertNotIn("Total Cells", rows)
        self.assertIn("cells/D", rows["Charge Res."])

    def test_dynamic_direct_after_initialise_uses_actual_counts(self):
        self.tab.cmb_source.setCurrentText(DIRECT_SOURCE)
        self.tab.cmb_mesh_mode.setCurrentText(DYNAMIC_MESH)
        self.tab.mark_initialized("case", actual_cells=18_650, charge_cells=412)
        rows = self._visible()
        self.assertEqual(
            list(rows),
            [
                "Method",
                "Finest Cell",
                "Charge Radius",
                "Charge Res.",
                "Charge Cells",
                "Total Cells",
            ],
        )
        self.assertEqual(rows["Charge Cells"], "412")
        self.assertEqual(rows["Total Cells"], "18,650")

    def test_runtime_total_updates_without_changing_labels(self):
        self.tab.cmb_source.setCurrentText(DIRECT_SOURCE)
        self.tab.cmb_mesh_mode.setCurrentText(DYNAMIC_MESH)
        self.tab.mark_initialized("case", actual_cells=18_650, charge_cells=412)
        self.tab.set_simulation_state(SimulationState2D.RUNNING)
        labels_before = list(self._visible())
        self.tab._on_cell_count_updated(23_400)
        rows = self._visible()
        self.assertEqual(list(rows), labels_before)
        self.assertEqual(rows["Total Cells"], "23,400")
        self.assertEqual(rows["Charge Cells"], "412")

    def test_fixed_remap_has_no_charge_rows(self):
        self.tab.cmb_source.setCurrentText(REMAP_SOURCE)
        self.tab.cmb_mesh_mode.setCurrentText(FIXED_MESH)
        self.tab._refresh_derived()
        rows = self._visible()
        self.assertEqual(
            list(rows),
            ["Method", "Radius Cells", "Height Cells", "Cell Size", "Total Cells"],
        )
        self.assertNotIn("Charge Radius", rows)
        self.assertNotIn("Charge Res.", rows)
        self.assertNotIn("Charge Cells", rows)

    def test_direct_charge_shows_nominal_and_initialized_quantities(self):
        from material_catalog import MATERIALS

        self.tab.cmb_source.setCurrentText(DIRECT_SOURCE)
        self.tab.cmb_mesh_mode.setCurrentText(FIXED_MESH)
        self.tab.cmb_method.setCurrentText("Ideal-Gas")
        self.tab.spin_radius.setValue(0.30)
        self.tab.spin_height.setValue(0.40)
        self.tab.spin_cell.setValue(0.015)
        self.tab.spin_hob.setValue(0.20)
        self.tab.spin_mass.setValue(1.0)
        self.tab.spin_density.setValue(1630.0)
        self.tab._refresh_derived()
        self._assert_charge_notice_hidden()
        self.assertEqual(self.tab.spin_density.value(), 1630.0)
        self.assertEqual(MATERIALS["TNT"]["rho"], 1630)
        self.tab.cmb_method.setCurrentText("JWL")
        self.tab._refresh_derived()
        self._assert_charge_notice_hidden()
        self.assertEqual(self.tab.spin_density.value(), 1630.0)
        self.tab.cmb_method.setCurrentText("Ideal-Gas")
        self.tab.chk_partial.setChecked(True)
        self.tab._refresh_derived()
        self._assert_charge_notice_hidden()
        self.assertEqual(self.tab.lbl_info_actual.text(), "14 full + 14 partial")
        self.tab.cmb_mesh_mode.setCurrentText(DYNAMIC_MESH)
        self.assertFalse(self.tab.chk_partial.isChecked())
        self.assertFalse(self.tab.chk_partial.isVisible())
        self.assertFalse(self.tab.get_case_inputs().partial_cell_initialization)

    def test_domain_match_is_silent_and_mismatch_warns(self):
        self.assertTrue(self.tab.lbl_info_warning.isHidden())
        self.assertNotIn(
            "Requested and effective domain match",
            self.tab.lbl_info_warning.text(),
        )
        self.tab.spin_radius.setValue(1.53)
        self.tab._refresh_derived()
        self.assertFalse(self.tab.lbl_info_warning.isHidden())
        self.assertEqual(
            self.tab.lbl_info_warning.text(),
            "Warning: Effective domain differs from requested.",
        )

    def test_info_container_preserves_left_layout_structure(self):
        self.assertIs(self.tab.info_frame.parentWidget(), self.tab.input_tabs.parentWidget())
        self.assertFalse(isinstance(self.tab.info_frame, QScrollArea))
        self.assertTrue(self.tab.info_frame.isAncestorOf(self.tab.info_body))
        self.assertEqual(
            self.tab.info_frame.objectName(), "cylindrical2dInfoPanel"
        )
        self.assertEqual(self.tab.info_body.objectName(), "cylindrical2dInfoBody")
        header = self.tab.lbl_info_header
        self.assertIn("palette(window)", header.styleSheet())
        self.assertIn("font-weight:bold", header.styleSheet().replace(" ", ""))
        sample = next(iter(self.tab._info_row_widgets.values()))[0]
        row_h = max(sample.sizeHint().height(), sample.fontMetrics().height() + 4)
        self.assertGreaterEqual(self.tab.info_body.height(), 5 * row_h)
        for label, _value in self.tab._info_row_widgets.values():
            self.assertIn("font-weight: bold", label.styleSheet())

    def test_initialized_charge_count_reads_only_initial_alpha_field(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "0"))
            with open(
                os.path.join(root, "0", "alpha.c4"), "w", encoding="utf-8"
            ) as stream:
                stream.write(
                    "internalField nonuniform List<scalar>\n"
                    "5\n(\n0\n1\n0.25\n1\n0\n)\n;\n"
                )
            self.assertEqual(count_initialized_charge_cells(root), 3)

    def test_seeded_notice_uses_measured_mass_not_the_base_estimate(self):
        from charge_mass_2d import record_measured_charge

        self._set_fixed_direct_fixture()
        self.tab.cmb_method.setCurrentText("JWL")
        self.tab.cmb_mesh_mode.setCurrentText(DYNAMIC_MESH)
        self.tab.spin_mass.setValue(1.0)
        self.tab.spin_density.setValue(1630.0)
        self.tab.cmb_seed_mode.setCurrentText("Manual")
        self.tab.spin_seed_level.setValue(1)
        with tempfile.TemporaryDirectory() as root:
            record_measured_charge(
                root,
                {
                    "prescribed_density_kg_m3": 1630.0,
                    "requested_mass_kg": 1.0,
                    "represented_mass_kg": 0.97,
                    "mass_discrepancy": -0.03,
                    "sector_mass_kg": 0.97 / 36.0,
                    "revolution_factor": 36.0,
                    "base_mesh_represented_mass_kg": 0.86,
                    "base_mesh_discrepancy": -0.14,
                    "base_mesh_cells": 18,
                    "cell_size_m": self.tab.spin_cell.value(),
                },
            )
            self.tab._active_case_dir = root
            self.tab.set_simulation_state(SimulationState2D.INITIALIZED)
            self.tab._refresh_derived()
            from physical_charge_geometry import physical_charge_geometry
            from axisymmetric_2d import validate_case_inputs_2d

            inputs = self.tab.get_case_inputs()
            result = validate_case_inputs_2d(inputs)
            text = self.tab._charge_representation_text(
                inputs, result.domain, physical_charge_geometry(inputs), result
            )
        self.assertIn("After initialization the mesh represents 0.97 kg", text)
        self.assertIn("base mesh would represent 0.86 kg", text)
        self.assertIn("multiplies by 36", text)
        self.assertNotIn("1896", text)
        self.assertIn("density-gradient indicator is 0", text)
        self._assert_charge_notice_hidden()
        self.assertNotIn("Charge density stays", self.tab.lbl_info_warning.text())
        self.assertNotIn("density-gradient", self.tab.lbl_info_warning.text())

    def test_empty_selection_shows_only_that_sentence(self):
        self.tab.set_case_inputs(
            {
                "initialization_source": DIRECT_SOURCE,
                "source_model": "JWL_DETONATION",
                "charge_shape": "Hemisphere",
                "mesh_mode": DYNAMIC_MESH,
                "material_name": "TNT",
                "mass_kg": 1.0,
                "rho_charge": 1630.0,
                "radius": 0.8,
                "height": 0.8,
                "cell_size": 0.2,
                "height_of_burst": 0.0,
                "charge_seed_mode": "Manual",
                "charge_refinement_level": 4,
                "dyn_refine_max": 4,
                "partial_cell_initialization": False,
            }
        )
        self.tab._refresh_derived()
        from physical_charge_geometry import physical_charge_geometry
        from axisymmetric_2d import validate_case_inputs_2d

        inputs = self.tab.get_case_inputs()
        result = validate_case_inputs_2d(inputs)
        text = self.tab._charge_representation_text(
            inputs, result.domain, physical_charge_geometry(inputs), result
        )
        self.assertFalse(text.startswith("No cell centre lies inside"))
        label = self.tab.lbl_charge_representation
        self.assertEqual(label.text(), "")
        self.assertTrue(label.isHidden())
        self.assertNotIn(Tab2D._EMPTY_SELECTION_NOTICE, self.tab.lbl_info_warning.text())

    def test_unrefined_initialization_still_warns_when_no_centre_is_inside(self):
        for mesh_mode, seed_mode in (
            (FIXED_MESH, "Off"),
            (DYNAMIC_MESH, "Off"),
        ):
            self.tab.set_case_inputs(
                {
                    "initialization_source": DIRECT_SOURCE,
                    "source_model": "JWL_DETONATION",
                    "charge_shape": "Hemisphere",
                    "mesh_mode": mesh_mode,
                    "material_name": "TNT",
                    "mass_kg": 1.0,
                    "rho_charge": 1630.0,
                    "radius": 0.8,
                    "height": 0.8,
                    "cell_size": 0.2,
                    "height_of_burst": 0.0,
                    "charge_seed_mode": seed_mode,
                    "charge_refinement_level": 0,
                    "dyn_refine_max": 4,
                    "partial_cell_initialization": False,
                }
            )
            self.tab._refresh_derived()
            from physical_charge_geometry import physical_charge_geometry
            from axisymmetric_2d import validate_case_inputs_2d

            inputs = self.tab.get_case_inputs()
            result = validate_case_inputs_2d(inputs)
            text = self.tab._charge_representation_text(
                inputs, result.domain, physical_charge_geometry(inputs), result
            )
            self.assertTrue(
                text.startswith("No cell centre lies inside"),
                msg=f"{mesh_mode} / {seed_mode}: {text}",
            )
            label = self.tab.lbl_charge_representation
            self.assertEqual(label.text(), Tab2D._EMPTY_SELECTION_NOTICE)
            self.assertFalse(label.isHidden())

    def test_begin_unrefine_suppresses_the_startup_removal_notice(self):
        self.tab.cmb_source.setCurrentText(DIRECT_SOURCE)
        self.tab.cmb_mesh_mode.setCurrentText(DYNAMIC_MESH)
        self.tab.cmb_seed_mode.setCurrentText("Manual")
        self.tab.spin_seed_level.setValue(4)
        self.tab.chk_begin_unrefine.setChecked(True)
        self.tab.spin_begin_unrefine.setValue(1.0e-5)
        self.tab._refresh_derived()
        from physical_charge_geometry import physical_charge_geometry
        from axisymmetric_2d import validate_case_inputs_2d

        inputs = self.tab.get_case_inputs()
        result = validate_case_inputs_2d(inputs)
        text = self.tab._charge_representation_text(
            inputs, result.domain, physical_charge_geometry(inputs), result
        )
        self.assertNotIn("removed before the wave", text)
        self._assert_charge_notice_hidden()
        self.assertIn("indicator 0", self.tab.spin_unrefine_threshold.toolTip())
        self.assertIn("beginUnrefine", self.tab.chk_begin_unrefine.toolTip())


if __name__ == "__main__":
    unittest.main()
