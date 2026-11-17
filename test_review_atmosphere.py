"""R-091: generated ambient density must satisfy the written BlastFoam EOS."""
import re
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace

from generator_1d import Generator1D
from generator_2d import Generator2D
from generator_3d import Generator3D
from models_2d import CaseInputs2D
from test_generator_1d import _inputs, _rec
from test_generator_3d import _minimal


class GeneratedAtmosphereTests(unittest.TestCase):
    def test_each_dimension_uses_its_own_pressure_temperature_and_written_eos(self):
        with tempfile.TemporaryDirectory() as root:
            cases = [
                (Generator1D(root).generate('one', replace(_inputs('Reflect'), p_atm=80000, t_atm=250), _rec()), 80000, 250),
                (Generator2D(root).generate('two', replace(CaseInputs2D(), p_atm=90000, t_atm=310)), 90000, 310),
                (Generator3D(root).generate('three', _minimal(p_atm=110000, t_atm=330)), 110000, 330),
            ]
            for case, pressure, temperature in cases:
                with self.subTest(case=case):
                    phase = (Path(case)/'constant/phaseProperties').read_text()
                    air = phase[phase.rfind('\nair\n'):]
                    gamma = float(re.search(r'gamma\s+([\d.e+-]+)', air)[1])
                    cv = float(re.search(r'Cv\s+([\d.e+-]+)', air)[1])
                    rho_text = (Path(case)/'0.orig/rho.air').read_text()
                    rho = float(re.search(r'internalField\s+uniform\s+([\d.e+-]+)', rho_text)[1])
                    self.assertAlmostEqual((gamma-1)*rho*cv*temperature, pressure, delta=pressure*1e-10)

    def test_invalid_atmosphere_rejected_before_creating_case(self):
        with tempfile.TemporaryDirectory() as root:
            for value in [0, -1, float('nan'), float('inf')]:
                with self.subTest(value=value):
                    with self.assertRaises(ValueError):
                        Generator1D(root).generate('bad', replace(_inputs('Reflect'), t_atm=value), _rec())
                    self.assertFalse((Path(root)/'bad').exists())


if __name__ == '__main__':
    unittest.main()
