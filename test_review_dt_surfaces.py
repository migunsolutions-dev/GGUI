import unittest
import tempfile
from pathlib import Path
from generator_3d import Generator3D
from test_generator_3d import _minimal


class DtSurfaceTests(unittest.TestCase):
    def test_no_hidden_surface_when_no_sections_exist(self):
        with tempfile.TemporaryDirectory() as root:
            case=Generator3D(root).generate('case',_minimal(write_surfaces=True,surface_planes=()))
            control=(Path(case)/'system/controlDict').read_text()
            self.assertNotIn('sectionsVTK',control)
            self.assertNotIn('midXY',control)

    def test_loaded_dt_preserved_until_relevant_edit(self):
        from PyQt5.QtWidgets import QApplication
        from tab_3d_general import TabGeneral3D
        from probes_model import ProbesModel
        app=QApplication.instance() or QApplication([])
        tab=TabGeneral3D(ProbesModel())
        try:
            tab.set_case_inputs({'delta_t':1.234e-8})
            self.assertEqual(tab._compute_safe_dt(),1.234e-8)
            tab.scell.setValue(tab.scell.value()/2)
            self.assertNotEqual(tab._compute_safe_dt(),1.234e-8)
            self.assertIsNone(tab._delta_t_loaded)
        finally:tab.close()


if __name__=='__main__':unittest.main()
