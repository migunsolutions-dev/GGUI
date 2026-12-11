"""1D source-model list: JWL default, IG persists, JWL editor disabled on IG."""

from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")

from PyQt5.QtWidgets import QApplication

from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL
from tab_1d import Tab1D


def _app():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


class Tab1DSourceModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def test_jwl_is_the_initial_default(self):
        tab = Tab1D()
        self.assertEqual(tab.selected_source_model(), SOURCE_MODEL_JWL)
        self.assertEqual(tab.combo_source.currentData(), SOURCE_MODEL_JWL)
        inputs = tab.get_case_inputs()
        self.assertEqual(inputs.source_model, SOURCE_MODEL_JWL)

    def test_ig_round_trips_through_get_and_set(self):
        tab = Tab1D()
        tab.combo_source.setCurrentIndex(tab.combo_source.findData(SOURCE_MODEL_IG))
        data = tab.get_case_inputs().__dict__
        self.assertEqual(data["source_model"], SOURCE_MODEL_IG)
        other = Tab1D()
        other.set_case_inputs(data)
        self.assertEqual(other.selected_source_model(), SOURCE_MODEL_IG)
        self.assertEqual(other.combo_source.currentData(), SOURCE_MODEL_IG)

    def test_ig_disables_jwl_coefficient_editor(self):
        tab = Tab1D()
        tab.combo_comp.setCurrentText("Custom")
        tab.combo_source.setCurrentIndex(tab.combo_source.findData(SOURCE_MODEL_JWL))
        self.assertTrue(tab.btn_edit_comp.isEnabled())
        tab.combo_source.setCurrentIndex(tab.combo_source.findData(SOURCE_MODEL_IG))
        self.assertFalse(tab.btn_edit_comp.isEnabled())

    def test_saved_custom_coefficients_round_trip(self):
        tab = Tab1D()
        saved = {
            "rho": 1500.0,
            "A": 123456789.0,
            "B": 23456789.0,
            "R1": 3.2,
            "R2": 1.3,
            "omega": 0.27,
            "E0": 3.5e6,
        }
        tab.set_case_inputs(
            {
                "material_name": "Custom",
                "material_props": saved,
                "rho_charge": 1500.0,
                "energy_j_per_kg": 3.5e6,
            }
        )
        loaded = tab.get_case_inputs()
        self.assertEqual(loaded.material_name, "Custom")
        self.assertEqual(loaded.material_props["A"], 123456789.0)
        self.assertEqual(loaded.material_props["R1"], 3.2)
        self.assertEqual(loaded.material_props["omega"], 0.27)
        tab.set_case_inputs({"material_name": "TNT", "rho_charge": 1630.0})
        self.assertEqual(tab.get_selected_material_properties()["A"], 371.2e9)

    def test_custom_editor_stores_coefficients_without_using_the_catalog(self):
        tab = Tab1D()
        tab.combo_comp.setCurrentText("Custom")
        self.assertEqual(tab.btn_edit_comp.receivers(tab.btn_edit_comp.clicked), 1)
        tab._apply_custom_jwl(
            {"rho": 1500.0, "A": 123456789.0, "B": 23456789.0, "R1": 3.2, "R2": 1.3, "omega": 0.27, "E0": 3.5e6}
        )
        loaded = tab.get_case_inputs()
        self.assertEqual(loaded.material_props["A"], 123456789.0)
        self.assertEqual(loaded.material_props["R1"], 3.2)
        self.assertEqual(loaded.material_props["omega"], 0.27)
        self.assertAlmostEqual(loaded.rho_charge, 1500.0)
        self.assertAlmostEqual(loaded.energy_j_per_kg, 3.5e6)

    def test_invalid_energy_does_not_invent_a_catalog_pressure(self):
        tab = Tab1D()
        tab.combo_source.setCurrentIndex(tab.combo_source.findData(SOURCE_MODEL_IG))
        tab.edit_energy.setText("bad input")
        self.assertIsNone(tab.charge_pressure_pa())
        tab.recalc_stats()
        with self.assertRaises(ValueError):
            tab.get_case_inputs()


if __name__ == "__main__":
    unittest.main()
