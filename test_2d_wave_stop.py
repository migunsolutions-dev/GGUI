"""2D outer-radius stop and meridional camera behaviour."""
from __future__ import annotations

import os
import tempfile
import unittest
from types import SimpleNamespace

from axisymmetric_viewer import AxisymmetricViewerWidget, _install_meridional_mouse
from completion_1d import (
    RUN_MODE_TERMINATE,
    STOP_REASON_WAVE_RADIUS_REACHED,
    CompletionRecord,
    resolve_arrival_probe,
    reset_2d_wave_stop_for_new_run,
    write_2d_wave_stop,
)


class ArrivalProbeTests(unittest.TestCase):
    def test_watchdog2d_probe_resolves_by_spherical_radius(self):
        with tempfile.TemporaryDirectory() as case:
            folder = os.path.join(case, "postProcessing", "watchdog2d", "0")
            os.makedirs(folder)
            # Probe at r=1.9, z=1.0. Spherical radius is the match key.
            with open(os.path.join(folder, "p"), "w", encoding="utf-8") as handle:
                handle.write("# Probe 0 (1.9 1 0)\n")
                handle.write("0 101325\n")
                handle.write("0.001 180000\n")
            found = resolve_arrival_probe(case, (1.9**2 + 1.0**2) ** 0.5)
            self.assertIsNotNone(found)
            fo, index, _loc, radius = found
            self.assertEqual(fo, "watchdog2d")
            self.assertEqual(index, 0)
            self.assertAlmostEqual(radius, (1.9**2 + 1.0**2) ** 0.5)

    def test_new_run_clears_arrival_without_a_1d_file(self):
        with tempfile.TemporaryDirectory() as case:
            write_2d_wave_stop(
                case,
                CompletionRecord(
                    mode=RUN_MODE_TERMINATE,
                    requested_stop_radius_m=2.0,
                    wave_radius_reached=True,
                    detected_arrival_time_s=0.01,
                    stop_reason=STOP_REASON_WAVE_RADIUS_REACHED,
                ),
            )
            reset_2d_wave_stop_for_new_run(case)
            from completion_1d import read_2d_wave_stop

            record = read_2d_wave_stop(case)
            self.assertFalse(record.wave_radius_reached)
            self.assertIsNone(record.detected_arrival_time_s)
            self.assertEqual(record.stop_reason, "")
            self.assertAlmostEqual(record.requested_stop_radius_m, 2.0)
            self.assertFalse(os.path.isfile(os.path.join(case, "ggui_1d_run_completion.json")))

    def test_ensure_moves_an_outside_probe_inside_the_wedge_face(self):
        import json

        from generators.generator_2d import ensure_2d_terminate_probe, wedge_outer_face_x

        with tempfile.TemporaryDirectory() as case:
            os.makedirs(os.path.join(case, "system"))
            with open(os.path.join(case, "case_2d.json"), "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "height_of_burst_m": 0.5,
                        "domain": {
                            "effective_radius": 1.5,
                            "effective_height": 1.5,
                            "cell_size": 0.01,
                        },
                    },
                    handle,
                )
            with open(os.path.join(case, "system", "controlDict"), "w", encoding="utf-8") as handle:
                handle.write(
                    "stopAt endTime;\nendTime 1e+15;\nfunctions\n{\n"
                    "    watchdog2d\n    {\n        type probes;\n"
                    "        probeLocations  ( ( 1.495 0.5 0 ) );\n    }\n}\n"
                )
            write_2d_wave_stop(
                case,
                CompletionRecord(
                    mode=RUN_MODE_TERMINATE,
                    requested_stop_radius_m=(1.495**2 + 0.5**2) ** 0.5,
                ),
            )
            self.assertTrue(ensure_2d_terminate_probe(case))
            with open(os.path.join(case, "system", "controlDict"), encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn("1.495 0.5", text)
            outer_x = wedge_outer_face_x(1.5)
            from generators.generator_2d import terminate_probe_rake

            expected = terminate_probe_rake(1.5, 1.5, 0.01, 0.5)
            body = text.split("probeLocations", 1)[1]
            xs = []
            ys = []
            for token in body.split("("):
                parts = token.replace(")", " ").split()
                if len(parts) < 3:
                    continue
                try:
                    xs.append(float(parts[0]))
                    ys.append(float(parts[1]))
                except ValueError:
                    continue
            self.assertGreaterEqual(len(ys), 7)
            self.assertTrue(all(x < outer_x for x in xs))
            self.assertAlmostEqual(min(ys), expected[0][1])
            self.assertAlmostEqual(max(ys), expected[-1][1])
            self.assertFalse(ensure_2d_terminate_probe(case))

    def test_ground_probe_triggers_terminate_while_hob_is_ambient(self):
        import time

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication

        QApplication.instance() or QApplication([])
        from solver_runner import SolverRunner

        with tempfile.TemporaryDirectory() as case:
            os.makedirs(os.path.join(case, "system"))
            with open(os.path.join(case, "system", "controlDict"), "w", encoding="utf-8") as handle:
                handle.write("stopAt endTime;\nendTime 1e+15;\n")
            hob = (1.49**2 + 0.5**2) ** 0.5
            write_2d_wave_stop(
                case,
                CompletionRecord(
                    mode=RUN_MODE_TERMINATE,
                    requested_stop_radius_m=hob,
                    p_atm=101325.0,
                ),
            )
            folder = os.path.join(case, "postProcessing", "watchdog2d", "0")
            os.makedirs(folder)
            with open(os.path.join(folder, "p"), "w", encoding="utf-8") as handle:
                handle.write("# Probe 0 (1.49 0.005 0)\n")
                handle.write("# Probe 1 (1.49 0.5 0)\n")
                handle.write("0 101325 101325\n")
                handle.write("0.0012 120000 101325\n")
            runner = SolverRunner(case)
            runner._run_started_at = time.time() - 5.0
            runner._check_watchdog_trigger(case)
            self.assertTrue(runner._watchdog_triggered)
            from completion_1d import read_2d_wave_stop

            record = read_2d_wave_stop(case)
            self.assertTrue(record.wave_radius_reached)
            self.assertEqual(record.probe_index, 0)
            self.assertAlmostEqual(record.detected_arrival_time_s, 0.0012)


class MeridionalCameraTests(unittest.TestCase):
    def test_live_refresh_keeps_mouse_pan_and_zoom(self):
        viewer = AxisymmetricViewerWidget.__new__(AxisymmetricViewerWidget)
        camera = SimpleNamespace(parallel_projection=True, parallel_scale=4.5)
        plotter = SimpleNamespace(
            camera_position=[(1.0, 2.0, 9.0), (1.0, 2.0, 0.0), (0.0, 1.0, 0.0)],
            camera=camera,
            enable_parallel_projection=lambda: None,
        )
        viewer._plotter = plotter
        viewer._shutdown = False
        viewer._axisymmetric_domain = (5.0, 8.0)
        viewer.mirrored_view = False
        AxisymmetricViewerWidget._apply_meridional_camera(viewer, force=False)
        self.assertEqual(plotter.camera_position[0], (1.0, 2.0, 9.0))
        self.assertEqual(camera.parallel_scale, 4.5)

    def test_tilted_camera_is_locked_back_to_a_flat_view(self):
        viewer = AxisymmetricViewerWidget.__new__(AxisymmetricViewerWidget)
        camera = SimpleNamespace(parallel_projection=False, parallel_scale=4.5)
        plotter = SimpleNamespace(
            camera_position=[(3.0, 4.0, 5.0), (0.0, 0.0, 0.0), (0.0, 0.0, 1.0)],
            camera=camera,
            enable_parallel_projection=lambda: None,
            enable_image_style=lambda: None,
            interactor=SimpleNamespace(SetInteractorStyle=lambda _style: None),
            view_xy=lambda: None,
        )
        viewer._plotter = plotter
        viewer._shutdown = False
        viewer._axisymmetric_domain = (5.0, 8.0)
        viewer.mirrored_view = False
        AxisymmetricViewerWidget._lock_flat_2d_view(viewer, fit=False)
        eye, focal, up = plotter.camera_position
        self.assertAlmostEqual(eye[0], focal[0])
        self.assertAlmostEqual(eye[1], focal[1])
        self.assertGreater(abs(eye[2] - focal[2]), 1.0)
        self.assertEqual(tuple(up), (0.0, 1.0, 0.0))
        self.assertTrue(camera.parallel_projection)

    def test_left_button_pans_instead_of_window_level(self):
        from unittest import mock

        captured = []

        class _Plotter:
            class _Interactor:
                def SetInteractorStyle(self, style):
                    captured.append(style)

            interactor = _Interactor()

        _install_meridional_mouse(_Plotter())
        style = captured[0]
        with mock.patch("axisymmetric_viewer._meridional_left_down") as down, mock.patch(
            "axisymmetric_viewer._meridional_left_up"
        ) as up:
            style.OnLeftButtonDown()
            style.OnLeftButtonUp()
        down.assert_called_once_with(style)
        up.assert_called_once_with(style)
