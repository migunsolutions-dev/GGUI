import os
import sys
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path
import numpy as np
from generator_3d import Generator3D
from test_remap_snapshot_1d import _write_time_dir


class EmbeddedRemapTests(unittest.TestCase):
    def script(self,case,source):
        Path(case).mkdir(exist_ok=True)
        Generator3D(str(case))._write_remap_radial_script(str(case),str(source),'0.1',(0,0,0))
        return runpy.run_path(str(Path(case)/'remap_radial.py'))

    def test_standalone_runtime_has_all_dependencies_and_actual_uniform_velocity(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'source';case=Path(root)/'target'
            _write_time_dir(str(source),'0.1')
            (source/'0.1/U').write_text('internalField uniform (3 4 0);')
            self.script(case,source)
            code='import sys,runpy; from pathlib import Path; sys.path.insert(0,sys.argv[1]); import completion_1d,models; assert Path(completion_1d.__file__).parent==Path(sys.argv[1]); d=runpy.run_path(str(Path(sys.argv[1])/"remap_radial.py")); a=d["_read_1d_data"](sys.argv[2],"0.1"); assert (a["U_mag"]==5).all()'
            result=subprocess.run([sys.executable,'-I','-c',code,str(case),str(source)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_missing_source_field_is_not_invented(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'source';_write_time_dir(str(source),'0.1')
            module=self.script(Path(root)/'target',source)
            (source/'0.1/rho.air').unlink()
            with self.assertRaises(ValueError):module['_read_1d_data'](str(source),'0.1')

    def test_receiver_missing_or_wrong_length_field_is_not_defaulted(self):
        with tempfile.TemporaryDirectory() as root:
            module=self.script(Path(root)/'target',root)
            _write_time_dir(root,'0.orig')
            with self.assertRaises(ValueError):module['_read_0_orig_internal'](str(Path(root)/'0.orig'),'p',9)
            (Path(root)/'0.orig/rho.air').unlink()
            with self.assertRaises(ValueError):module['_read_0_orig_internal'](str(Path(root)/'0.orig'),'rho.air',8)

    def test_specific_time_never_selects_nearest(self):
        with tempfile.TemporaryDirectory() as root:
            module=self.script(Path(root)/'target',root)
            (Path(root)/'0.1').mkdir()
            resolved,_=module['_resolve_time_dir'](root,'0.10001')
            self.assertIsNone(resolved)
            resolved,_=module['_resolve_time_dir'](root,'1e-1')
            self.assertEqual(resolved,'0.1')

    def test_2d_time_helper_does_not_choose_close_time(self):
        from remap_fields_2d import _resolve_time_dir
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/'0.1').mkdir()
            self.assertIsNone(_resolve_time_dir(root,'0.10000000001'))
            self.assertEqual(_resolve_time_dir(root,'1e-1'),'0.1')

    def test_handoff_radius_metadata_rejects_corruption(self):
        from remap_native_io import read_handoff_radius
        import json
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'ggui_remap_handoff.json'
            with self.assertRaises(ValueError):
                read_handoff_radius(root)
            for value in ('{', '[]', '{}', '{"remap_radius_m": null}'):
                path.write_text(value)
                with self.subTest(value=value), self.assertRaises(ValueError):
                    read_handoff_radius(root)
            for radius in (True, 0, -1, float('nan'), float('inf')):
                path.write_text(json.dumps({'remap_radius_m':radius}))
                with self.subTest(radius=radius), self.assertRaises(ValueError):
                    read_handoff_radius(root)
            path.write_text(json.dumps({'remap_radius_m':0.22}))
            self.assertEqual(read_handoff_radius(root),0.22)
            module=self.script(Path(root)/'target',root)
            script=(Path(root)/'target/remap_radial.py').read_text()
            self.assertIn('read_handoff_radius(SOURCE_1D_CASE)',script)

    def test_corrupt_snapshot_is_not_ignored(self):
        with tempfile.TemporaryDirectory() as root:
            _write_time_dir(root,'0.1')
            module=self.script(Path(root)/'target',root)
            (Path(root)/'ggui_remap_snapshot_1d.json').write_text('{}')
            with self.assertRaises(ValueError):module['main']()

if __name__=='__main__':unittest.main()
