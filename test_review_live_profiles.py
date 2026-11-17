import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from solver_runner import SolverRunner
from tab_1d import Tab1D


class LiveProfileTests(unittest.TestCase):
    def test_reader_preserves_nonuniform_probe_order(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'p'
            p.write_text('# Probe 0 (0.1 0 0)\n# Probe 1 (0.3 0.4 0)\n# Probe 2 (0.9 0 0)\n0.01 100 200 300\n')
            runner=SolverRunner(root)
            runner._probe_file=str(p);runner._probe_pos=0
            runner._total_lines_read=0;runner._last_time_val=0
            result=runner._read_new_probe_lines()
            self.assertEqual(result[1],[100,200,300])
            self.assertEqual(runner.live_probe_radii,(.1,.5,.9))

    def test_plot_uses_actual_coordinates_and_refuses_missing(self):
        axes=Mock()
        tab=SimpleNamespace(_live_probe_radii=(.1,.5,.9),canvas=SimpleNamespace(axes=axes),
                            spin_press=SimpleNamespace(value=lambda:100),_style_overpressure_axes=Mock())
        Tab1D._apply_live_profile(tab,[110,120,130],.01)
        self.assertEqual(axes.plot.call_args.args[0],(.1,.5,.9))
        self.assertEqual(axes.plot.call_args.args[1],[10,20,30])
        axes.reset_mock();tab._live_probe_radii=()
        Tab1D._apply_live_profile(tab,[110,120,130],.01)
        axes.plot.assert_not_called()


if __name__=='__main__':unittest.main()
