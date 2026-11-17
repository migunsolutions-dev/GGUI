import unittest
from case_loader import _detect_material
from material_validation import validate_material_definition


class ImportMaterialTests(unittest.TestCase):
    def test_density_does_not_name_material_or_invent_energy(self):
        for density in (1630, 1601, 1770, 840, 1234):
            data={'reactants_rho0':density,'jwl_A':123.0}
            _detect_material(data)
            self.assertEqual(data['material_name'],'Custom')
            self.assertEqual(data['custom_material_props'],{'rho':density,'A':123.0})
            self.assertNotIn('energy_j_per_kg',data)
            self.assertTrue(validate_material_definition('Custom',data['custom_material_props']))

    def test_explicit_energy_is_preserved(self):
        data={'rho_charge':1600,'energy_j_per_kg':1234567}
        _detect_material(data)
        self.assertEqual(data['custom_material_props']['energy'],1234567)

    def test_no_activation_does_not_imply_remap(self):
        from PyQt5.QtWidgets import QApplication
        from tab_3d_general import TabGeneral3D
        from probes_model import ProbesModel
        app=QApplication.instance() or QApplication([])
        tab=TabGeneral3D(ProbesModel())
        try:
            tab.set_case_inputs({'activation_model':'none'})
            self.assertFalse(tab.get_case_inputs().remap_enabled)
            self.assertEqual(tab.get_case_inputs().activation_model_ui,'none')
            tab.set_case_inputs({'remap_enabled':True})
            self.assertTrue(tab.get_case_inputs().remap_enabled)
        finally:
            tab.close()

    def test_partial_custom_load_cannot_inherit_previous_case_properties(self):
        from PyQt5.QtWidgets import QApplication
        from tab_3d_general import TabGeneral3D
        app=QApplication.instance() or QApplication([])
        from probes_model import ProbesModel
        tab=TabGeneral3D(ProbesModel())
        try:
            tab.set_case_inputs({'material_name':'Custom','custom_material_props':{'rho':1630,'A':123.0}})
            inputs=tab.get_case_inputs()
            self.assertIsNone(inputs.energy_j_per_kg)
            self.assertEqual(inputs.material_props,{'rho':1630,'A':123.0})
            self.assertTrue(validate_material_definition(inputs.material_name,inputs.material_props))
        finally:
            tab.close()


if __name__=='__main__':unittest.main()
