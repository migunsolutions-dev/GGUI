"""R-014: physical initiation points must never be silently relocated."""
import tempfile
import unittest
from pathlib import Path
from generator_3d import Generator3D
from test_generator_3d import _minimal

class InitiationIntegrityTests(unittest.TestCase):
    def test_outside_or_nonfinite_manual_point_blocks_before_writes(self):
        for point in [(3,0,2),(0,0,-1),(float('nan'),0,2),(float('inf'),0,2)]:
            with self.subTest(point=point),tempfile.TemporaryDirectory() as root:
                with self.assertRaisesRegex(ValueError,'initiation'):
                    Generator3D(root).generate('bad',_minimal(ignition_mode='Manual',initiation_point=point))
                self.assertFalse((Path(root)/'bad').exists())

    def test_valid_manual_point_is_written_unchanged(self):
        with tempfile.TemporaryDirectory() as root:
            case=Generator3D(root).generate('valid',_minimal(ignition_mode='Manual',initiation_point=(0.25,0.5,1.5)))
            text=(Path(case)/'constant/phaseProperties').read_text()
            self.assertIn('points ((0.25 0.5 1.5));',text)

if __name__=='__main__':unittest.main()
