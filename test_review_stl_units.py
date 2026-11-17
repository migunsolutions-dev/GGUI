import unittest
import tempfile
from pathlib import Path
from dataclasses import asdict
import numpy as np
from geometry_units import stl_scale_to_metres
from models import ObstacleData
from generator_3d import Generator3D
from test_generator_3d import _minimal


class StlUnitTests(unittest.TestCase):
    def test_cylinder_preview_uses_authoritative_dimensions_and_axis(self):
        from viewer_widget import charge_preview_mesh
        from physical_charge_geometry import physical_charge_geometry
        inputs=_minimal(charge_shape="Cylinder",charge_aspect=3,mass_kg=10,rho_charge=1600)
        geom=physical_charge_geometry(inputs)
        mesh=charge_preview_mesh({"geometry":geom,"center":(1,2,3),"axis":"Y"})
        bounds=mesh.bounds
        self.assertAlmostEqual(bounds[3]-bounds[2],geom.length_m,places=5)
        self.assertAlmostEqual(bounds[1]-bounds[0],2*geom.cylinder_radius_m,places=5)

    def test_units_and_legacy_scale(self):
        self.assertEqual(stl_scale_to_metres(2,'mm'),.002)
        self.assertEqual(stl_scale_to_metres(.001),.001)
        with self.assertRaises(ValueError):stl_scale_to_metres(1,'unknown')
        original=ObstacleData('x.stl','x',units='mm')
        self.assertEqual(ObstacleData(**asdict(original)).units,'mm')

    def test_millimetre_geometry_matches_legacy_total_scale(self):
        import pyvista as pv
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'cube.stl'
            pv.Cube(x_length=1000,y_length=1000,z_length=1000).triangulate().save(source)
            meshes=[]
            for name,scale,units in [('explicit',1,'mm'),('legacy',.001,'m')]:
                inputs=_minimal(obstacles=[ObstacleData(str(source),'cube',scale=scale,offset_x=2,units=units)])
                case=Path(root)/name
                Generator3D(root)._setup_obstacles(str(case),inputs)
                meshes.append(pv.read(case/'constant/triSurface/obs0_cube.stl'))
            np.testing.assert_allclose(meshes[0].bounds,meshes[1].bounds)
            np.testing.assert_allclose(meshes[0].bounds,[1.5,2.5,-.5,.5,-.5,.5])


if __name__=='__main__':unittest.main()
