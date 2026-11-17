import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from source_capabilities import model_status, ModelStatus
from generator_3d import Generator3D
from test_generator_3d import _minimal


class ModelCapabilityTests(unittest.TestCase):
    def test_ig_custom_requires_generic_properties_without_jwl(self):
        from material_validation import validate_material_definition
        from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL
        props={"rho":1600,"energy":4.5e6}
        self.assertEqual(validate_material_definition("Custom",props,source_model=SOURCE_MODEL_IG),[])
        self.assertTrue(validate_material_definition("Custom",props,source_model=SOURCE_MODEL_JWL))
        self.assertTrue(validate_material_definition("Custom",{"rho":1600},source_model=SOURCE_MODEL_IG))
        self.assertTrue(validate_material_definition("Custom",{"rho":-1,"energy":4.5e6},source_model=SOURCE_MODEL_IG))

    def test_discovery_is_not_support_or_validation(self):
        self.assertEqual(model_status("eos_model","JWL"),ModelStatus.SUPPORTED)
        self.assertEqual(model_status("eos_model","idealGas"),ModelStatus.DISCOVERED)

    def test_unsupported_model_rejects_before_case_creation(self):
        for field,token in (("eos_model","idealGas"),("activation_model_ui","none"),
                            ("thermo_model","eConst"),("thermo_model_air","ePolynomial")):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as root:
                inputs=replace(_minimal(),**{field:token})
                with self.assertRaisesRegex(ValueError,"Unsupported generation model"):
                    Generator3D(root).generate("invalid",inputs)
                self.assertEqual(list(Path(root).iterdir()),[])

    def test_discovered_choices_disabled_and_loaded_token_preserved(self):
        from PyQt5.QtWidgets import QApplication, QComboBox
        from source_capabilities import configure_model_choices
        app=QApplication.instance() or QApplication([])
        combo=QComboBox();combo.addItems(["JWL","idealGas","externalEOS"])
        combo.setCurrentText("externalEOS")
        configure_model_choices(combo,"eos_model")
        self.assertEqual(combo.currentText(),"externalEOS")
        self.assertFalse(combo.isEditable())
        self.assertTrue(combo.model().item(0).isEnabled())
        self.assertFalse(combo.model().item(1).isEnabled())
        combo.close()


if __name__=="__main__":unittest.main()
