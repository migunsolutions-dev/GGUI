"""Review P0 guardrails: no fabricated remap fields or solver geometry."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from remap_snapshot_1d import capture_arrays_from_time_dir, resolve_remap_source, SNAPSHOT_JSON
from test_remap_snapshot_1d import _write_time_dir, _write_vector
from test_generator_3d import _minimal
from generator_3d import Generator3D
from models import ObstacleData


class RemapCaptureIntegrityTests(unittest.TestCase):
    def fixture(self, root):
        _write_time_dir(root,'0.1')
        _write_vector(str(Path(root)/'0.1/C'),'C',np.linspace(.01,1,8))

    def test_missing_required_fields_rejected(self):
        for field in ['p','T','U','rho.air','rho.c4','alpha.c4','C']:
            with self.subTest(field=field), tempfile.TemporaryDirectory() as root:
                self.fixture(root)
                (Path(root)/'0.1'/field).unlink()
                self.assertIsNone(capture_arrays_from_time_dir(root,'0.1'))

    def test_uniform_velocity_is_used_instead_of_zero(self):
        with tempfile.TemporaryDirectory() as root:
            self.fixture(root)
            (Path(root)/'0.1/U').write_text('internalField uniform (3 4 0);')
            arrays=capture_arrays_from_time_dir(root,'0.1')
            np.testing.assert_allclose(arrays['U_mag'],5.)

    def test_malformed_uniform_is_not_zero(self):
        with tempfile.TemporaryDirectory() as root:
            self.fixture(root)
            (Path(root)/'0.1/U').write_text('internalField uniform ();')
            self.assertIsNone(capture_arrays_from_time_dir(root,'0.1'))

    def test_half_snapshot_blocks_fallback(self):
        with tempfile.TemporaryDirectory() as root:
            self.fixture(root)
            (Path(root)/SNAPSHOT_JSON).write_text('{}')
            result=resolve_remap_source(root)
            self.assertTrue(result.blocked)
            self.assertFalse(result.ok)


class StlIntegrityTests(unittest.TestCase):
    def test_successful_transform_matches_requested_coordinates(self):
        import pyvista as pv
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'source.stl'
            original=pv.Cube().triangulate()
            original.save(str(source))
            obstacle=ObstacleData(str(source),'sample',scale=.001,offset_x=2,offset_y=3,offset_z=4)
            inputs=_minimal(obstacles=(obstacle,))
            Generator3D(root)._setup_obstacles(str(Path(root)/'case'),inputs)
            written=pv.read(str(Path(root)/'case/constant/triSurface/obs0_source.stl'))
            np.testing.assert_allclose(written.bounds,[1.9995,2.0005,2.9995,3.0005,3.9995,4.0005],rtol=2e-6)

    def test_transform_without_backend_blocks(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'source.stl'
            source.write_text('solid empty\nendsolid empty\n')
            inputs=_minimal(obstacles=(ObstacleData(str(source),'sample',scale=.001),))
            with patch('generator_3d.pv',None):
                with self.assertRaisesRegex(RuntimeError,'transform'):
                    Generator3D(root)._setup_obstacles(str(Path(root)/'case'),inputs)

    def test_read_failure_never_copies_original(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'source.stl'
            source.write_text('not an STL')
            inputs=_minimal(obstacles=(ObstacleData(str(source),'sample',scale=2),))
            with patch('generator_3d.pv') as backend:
                backend.read.side_effect=ValueError('corrupt STL')
                with self.assertRaises(RuntimeError):
                    Generator3D(root)._setup_obstacles(str(Path(root)/'case'),inputs)
            self.assertFalse((Path(root)/'case/constant/triSurface/obs0_source.stl').exists())


if __name__=='__main__': unittest.main()
