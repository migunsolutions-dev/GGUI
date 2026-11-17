"""R-037/R-040: unsupported remap sources cannot reach 3D generation."""
import tempfile
import unittest
from pathlib import Path
from generator_3d import Generator3D
from test_generator_3d import _minimal

class RemapGateTests(unittest.TestCase):
    def test_two_dimensional_source_rejected_before_generation(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(ValueError,'2D.*3D'):
                Generator3D(root).generate('bad',_minimal(remap_enabled=True,remap_source_type='2D'))
            self.assertFalse((Path(root)/'bad').exists())

    def test_ideal_gas_source_rejected_before_generation(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'source/constant'; source.mkdir(parents=True)
            (source/'phaseProperties').write_text('thermoType { equationOfState idealGas; }')
            with self.assertRaisesRegex(ValueError,'IG.*not.*supported'):
                Generator3D(root).generate('bad',_minimal(remap_enabled=True,remap_case_path=str(source.parent)))
            self.assertFalse((Path(root)/'bad').exists())

    def test_undersized_3d_destination_rejected_before_generation(self):
        import json
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / 'source'
            (source / 'constant').mkdir(parents=True)
            (source / 'constant' / 'phaseProperties').write_text(
                'phases (c4 air);\nequationOfState JWL;\n'
            )
            (source / 'case_1d.json').write_text(json.dumps({'radius': 1.5}))
            (source / 'ggui_1d_run_completion.json').write_text(
                json.dumps({'source_model': 'JWL_DETONATION'})
            )
            with self.assertRaisesRegex(ValueError, 'will not be clipped'):
                Generator3D(root).generate(
                    'small',
                    _minimal(
                        remap_enabled=True,
                        remap_case_path=str(source),
                        min_point=(0.0, 0.0, 0.0),
                        max_point=(1.0, 1.0, 1.0),
                        charge_center=(0.5, 0.5, 0.5),
                        remap_origin=(0.5, 0.5, 0.5),
                    ),
                )
            self.assertFalse((Path(root) / 'small').exists())

    def test_gui_disables_two_dimensional_source(self):
        from PyQt5.QtWidgets import QApplication
        from dialogs import RemapConfigDialog
        app=QApplication.instance() or QApplication([])
        dialog=RemapConfigDialog()
        self.assertFalse(dialog.rad_2d.isEnabled())
        dialog.close()

if __name__=='__main__': unittest.main()
