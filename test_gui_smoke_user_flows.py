"""Offscreen virtual-user smoke test for the real main window.

Launches BlastFoamApp, visits every top-level tab, and edits standard
inputs without starting a solver or writing a case.
"""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")

from PyQt5.QtWidgets import QApplication, QMessageBox

from main_new import BlastFoamApp


EXPECTED_TABS = (
    "Spherical – 1D",
    "Cylindrical – 2D",
    "General 3D",
    "Time-History Viewer",
    "Validation & Verification",
    "Run Plan",
    "PI-Curves",
    "Monte-Carlo",
    "Jotter",
    "Plotter",
)


def _cycle_combo(combo) -> None:
    count = combo.count()
    if count < 2:
        return
    combo.setCurrentIndex((combo.currentIndex() + 1) % count)


class GuiSmokeUserFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls._dialogs = [
            mock.patch.object(QMessageBox, "information", return_value=QMessageBox.Ok),
            mock.patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok),
            mock.patch.object(QMessageBox, "critical", return_value=QMessageBox.Ok),
            mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Yes),
        ]
        for patch in cls._dialogs:
            patch.start()

    @classmethod
    def tearDownClass(cls):
        for patch in cls._dialogs:
            patch.stop()

    def test_virtual_user_visits_every_tab_without_closing(self):
        caught = []
        previous_hook = sys.excepthook

        def _hook(exc_type, exc, tb):
            caught.append(exc)

        sys.excepthook = _hook
        win = BlastFoamApp()
        try:
            win.show()
            self.app.processEvents()
            self.assertTrue(win.isVisible())
            self.assertEqual(
                [win.tabs.tabText(i) for i in range(win.tabs.count())],
                list(EXPECTED_TABS),
            )
            self.assertIsNotNone(win.tab_1d.canvas)
            self.assertIsNotNone(win.tab_2d.viewer)
            self.assertIsNotNone(win.tab_3d.viewer)

            for index in range(win.tabs.count()):
                win.tabs.setCurrentIndex(index)
                self.app.processEvents()
                self.assertEqual(win.tabs.currentIndex(), index)
                self.assertTrue(win.isVisible())
                self.assertFalse(win.tabs.widget(index).isHidden())

            self._edit_1d(win)
            self._edit_2d(win)
            self._edit_3d(win)
            self._edit_time_history(win)
            self._edit_validation(win)
            self._edit_run_plan(win)
            self.app.processEvents()

            self.assertTrue(win.isVisible())
            self.assertFalse(win.tab_1d.canvas.isHidden())
            win.tabs.setCurrentWidget(win.tab_2d)
            self.app.processEvents()
            self.assertFalse(win.tab_2d.viewer.isHidden())
            win.tabs.setCurrentWidget(win.tab_3d)
            self.app.processEvents()
            self.assertFalse(win.tab_3d.viewer.isHidden())
            self.assertTrue(win.isVisible())
            self.assertFalse(caught, caught)
        finally:
            sys.excepthook = previous_hook
            win.close()
            self.app.processEvents()

    def _edit_1d(self, win):
        win.tabs.setCurrentWidget(win.tab_1d)
        tab = win.tab_1d
        tab.spin_mass.setValue(2.0)
        tab.spin_endtime.setValue(max(tab.spin_endtime.minimum(), 0.002))
        tab.spin_press.setValue(101300.0)
        _cycle_combo(tab.cmb_left)
        _cycle_combo(tab.cmb_right)
        self.app.processEvents()
        self.assertAlmostEqual(tab.spin_mass.value(), 2.0)
        self.assertTrue(win.isVisible())

    def _edit_2d(self, win):
        win.tabs.setCurrentWidget(win.tab_2d)
        tab = win.tab_2d
        tab.spin_mass.setValue(1.5)
        tab.spin_radius.setValue(max(tab.spin_radius.minimum(), 1.2))
        _cycle_combo(tab.cmb_material)
        _cycle_combo(tab.cmb_mesh_mode)
        if hasattr(tab, "chk_log_scale"):
            tab.chk_log_scale.setChecked(not tab.chk_log_scale.isChecked())
        self.app.processEvents()
        self.assertAlmostEqual(tab.spin_mass.value(), 1.5)
        self.assertTrue(win.isVisible())

    def _edit_3d(self, win):
        win.tabs.setCurrentWidget(win.tab_3d)
        tab = win.tab_3d
        tab.p0.setValue(101000.0)
        tab.t0.setValue(290.0)
        _cycle_combo(tab.combo_surface)
        _cycle_combo(tab.combo_load_quantity)
        _cycle_combo(tab.cmb_field)
        tab.chk_auto_range.setChecked(not tab.chk_auto_range.isChecked())
        self.app.processEvents()
        self.assertAlmostEqual(tab.p0.value(), 101000.0)
        self.assertTrue(win.isVisible())

    def _edit_time_history(self, win):
        win.tabs.setCurrentWidget(win.tab_time_history)
        tab = win.tab_time_history
        _cycle_combo(tab.cmb_import_variable)
        _cycle_combo(tab.cmb_legend_position)
        self.app.processEvents()
        self.assertTrue(win.isVisible())

    def _edit_validation(self, win):
        win.tabs.setCurrentWidget(win.tab_validation)
        _cycle_combo(win.tab_validation.combo_mode)
        self.app.processEvents()
        self.assertTrue(win.tab_validation.lbl_kb_info is not None)
        self.assertTrue(win.isVisible())

    def _edit_run_plan(self, win):
        win.tabs.setCurrentWidget(win.tab_run_plan)
        tab = win.tab_run_plan
        _cycle_combo(tab.stage)
        _cycle_combo(tab.metric)
        tab.use_tolerance.setChecked(not tab.use_tolerance.isChecked())
        self.app.processEvents()
        self.assertIsNotNone(tab.table)
        self.assertTrue(win.isVisible())


if __name__ == "__main__":
    unittest.main()
