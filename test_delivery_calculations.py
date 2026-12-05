"""Conservation, surface-load export, and burst-panel dictionary checks."""
import os
import tempfile
import unittest

import numpy as np

from validation.burst_panel import (
    create_baffles_dict,
    criterion_description,
    first_opening,
    relief_plane,
    topo_set_dict,
)
from validation.remap import (
    cells_on_ray,
    compare_cumulative,
    conserved_on_common_volume,
    spherical_cumulative,
    spherical_mass,
)
from validation.surface_loads import (
    SurfaceFace,
    reconstruct_loads_k,
    resultant_force,
    write_loads_k,
)


def _quad(name, origin, axis_a, axis_b, ids, times, pressure):
    o = np.asarray(origin, dtype=float)
    a = np.asarray(axis_a, dtype=float)
    b = np.asarray(axis_b, dtype=float)
    corners = tuple(tuple(p) for p in (o, o + a, o + a + b, o + b))
    return SurfaceFace(name, ids, corners, times, pressure)


class ConservationTests(unittest.TestCase):
    def test_cumulative_matches_spherical_mass_and_a_changed_destination(self):
        radius = [0.0, 0.5, 1.0]
        source = [2.0, 2.0, 2.0]
        destination = [2.2, 2.2, 2.2]
        _, cumulative = spherical_cumulative(radius, source)
        self.assertAlmostEqual(cumulative[-1], spherical_mass(radius, source), places=9)
        same = compare_cumulative(radius, source, radius, source)
        self.assertTrue(same.agrees)
        self.assertAlmostEqual(same.outer_difference, 0.0, places=9)
        changed = compare_cumulative(radius, source, radius, destination)
        self.assertAlmostEqual(changed.outer_difference, 0.1 * spherical_mass(radius, source), places=6)
        row = conserved_on_common_volume(
            "total_mass", radius, source, radius, destination, geometry="full sphere, 4π r² dr"
        )
        self.assertEqual(row.status, "compared")
        self.assertAlmostEqual(row.relative, 0.1, places=6)
        self.assertAlmostEqual(row.source_volume, row.destination_volume, places=6)

    def test_missing_destination_is_insufficient_evidence(self):
        row = conserved_on_common_volume(
            "total_energy", [0.0, 1.0], [1.0, 1.0], [], [], geometry="full sphere"
        )
        self.assertEqual(row.status, "insufficient evidence")
        self.assertIsNone(row.difference)

    def test_ray_keeps_only_the_requested_direction(self):
        points = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (2.0, 0.05, 0.0)]
        along = cells_on_ray(points, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 0.1)
        self.assertEqual(list(np.round(along, 5)), [1.0, 2.0])


class SurfaceLoadTests(unittest.TestCase):
    def test_uniform_wall_matches_pressure_times_area(self):
        face = _quad("wall", (0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 2, 3, 4), (0.0, 1.0), (2500.0, 2500.0))
        force = resultant_force([face], [0.0, 1.0])
        self.assertEqual(force.incomplete, ())
        self.assertAlmostEqual(force.force_n[0][2], 2500.0, places=6)
        self.assertAlmostEqual(force.force_n[0][0], 0.0, places=6)

    def test_nonuniform_faces_keep_their_own_pressure_and_sign(self):
        times = (0.0, 1.0)
        east = _quad("east", (1, 0, 0), (0, 1, 0), (0, 0, 1), (11, 12, 13, 14), times, (1000.0, 1000.0))
        north = _quad("north", (0, 1, 0), (0, 0, 1), (1, 0, 0), (21, 22, 23, 24), times, (4000.0, 4000.0))
        force = resultant_force([east, north], [1.0])
        self.assertAlmostEqual(force.force_n[0][0], 1000.0, places=6)
        self.assertAlmostEqual(force.force_n[0][1], 4000.0, places=6)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "loads.k")
            write_loads_k(path, [east, north])
            decoded = reconstruct_loads_k(path)
        self.assertEqual(decoded[0][1], (11, 12, 13, 14))
        self.assertEqual(decoded[1][1], (21, 22, 23, 24))
        self.assertAlmostEqual(decoded[0][2][0][1], 1000.0)
        self.assertAlmostEqual(decoded[1][2][0][1], 4000.0)

    def test_a_short_history_is_flagged(self):
        face = _quad("wall", (0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 2, 3, 4), (0.0, 0.2), (10.0, 10.0))
        force = resultant_force([face], [0.0, 1.0])
        self.assertTrue(force.incomplete)
        self.assertAlmostEqual(force.force_n[0][2], 10.0, places=6)
        self.assertEqual(force.force_n[1], (0.0, 0.0, 0.0))


class IllustrativeRemapTests(unittest.TestCase):
    def test_product_mass_fits_inside_total_mass(self):
        source_volume, destination_volume = 0.06545, 0.06488
        source_mass, destination_mass = 1.082, 1.070
        source_product, destination_product = 0.9981, 0.9912
        source_energy, destination_energy = 4.291, 4.247
        self.assertLess(source_product, source_mass)
        self.assertLess(destination_product, destination_mass)
        self.assertGreater(source_mass - source_product, 0.0)
        self.assertGreater(destination_mass - destination_product, 0.0)
        self.assertAlmostEqual((destination_volume - source_volume) / source_volume, -0.008709, places=5)
        self.assertAlmostEqual((destination_mass - source_mass) / source_mass, -0.01109, places=4)
        self.assertAlmostEqual((destination_product - source_product) / source_product, -0.006913, places=5)
        self.assertAlmostEqual((destination_energy - source_energy) / source_energy, -0.01025, places=4)


class BurstPanelTests(unittest.TestCase):
    def test_pressure_criterion_is_not_described_as_a_difference(self):
        text = create_baffles_dict(
            zone_name="relief", p_burst_pa=5.0e6, partial_burst=True, use_delta=False
        )
        self.assertIn("burstModel      pressure;", text)
        self.assertIn("pBurst          5000000;", text)
        self.assertIn("useDelta        no;", text)
        self.assertNotIn("pRef", text)
        description = criterion_description(use_delta=False)
        self.assertIn("larger of the two side pressures", description)
        self.assertNotIn("overpressure", description.lower())

    def test_delta_criterion_names_the_pressure_jump(self):
        text = create_baffles_dict(
            zone_name="relief", p_burst_pa=1.0e5, partial_burst=False, use_delta=True
        )
        self.assertIn("useDelta        yes;", text)
        self.assertIn("magnitude of the pressure jump", criterion_description(use_delta=True))

    def test_plane_and_opening_time_follow_the_written_field(self):
        self.assertAlmostEqual(relief_plane((0.0, 0.0, 0.0), (0.08, 0.08, 0.08), 0.005), 0.06)
        text = topo_set_dict(zone_name="relief", box=(0.05875, 0.005, 0.005, 0.06125, 0.075, 0.075))
        self.assertIn("sourceInfo", text)
        self.assertIn("setToFaceZone", text)
        self.assertIn("name    relief;", text)
        self.assertIsNone(first_opening([(0.0, 101325.0), (1e-5, 103000.0)], 101325.0))
        self.assertEqual(first_opening([(0.0, 101325.0), (1e-5, 180000.0)], 101325.0), 1e-5)

    def test_opening_time_is_the_panel_criterion_not_a_downstream_rise(self):
        from validation.burst_panel import criterion_value, first_criterion_time, relief_side_points
        from validation.surface_loads import reduce_pressure_history

        self.assertEqual(criterion_value(250000.0, 101325.0, use_delta=False), 250000.0)
        self.assertAlmostEqual(criterion_value(250000.0, 101325.0, use_delta=True), 148675.0)
        samples = [
            (0.0, 101325.0, 101325.0),
            (1e-7, 250000.0, 101325.0),
            (2e-7, 250000.0, 155000.0),
        ]
        self.assertEqual(first_criterion_time(samples, 200000.0, use_delta=False), 1e-7)
        self.assertIsNone(first_criterion_time(samples, 1.0e12, use_delta=False))
        sides = relief_side_points((0.0, 0.0, 0.0), (0.08, 0.08, 0.08), 0.005)
        self.assertAlmostEqual(sides["upstream"][0], 0.055)
        self.assertAlmostEqual(sides["downstream"][0], 0.065)
        history = reduce_pressure_history([0.0, 1e-5, 2e-5], [101325.0, 201325.0, 301325.0], 101325.0)
        self.assertAlmostEqual(history.peak_gauge_pa, 200000.0)
        self.assertAlmostEqual(history.impulse_pa_s, 2.0)
        self.assertTrue(history.truncated)
        returned = reduce_pressure_history([0.0, 1e-5, 2e-5], [101325.0, 201325.0, 101325.0], 101325.0)
        self.assertFalse(returned.truncated)
        self.assertAlmostEqual(returned.impulse_pa_s, 1.0)

    def test_startup_buffer_keeps_one_cell_inside_a_free_boundary(self):
        from types import SimpleNamespace

        from generator_3d import bounded_startup_buffer

        short = SimpleNamespace(
            charge_shape="Sphere",
            mass_kg=0.05,
            rho_charge=1630.0,
            cell_size=0.005,
            charge_center=(0.04, 0.04, 0.04),
            min_point=(0.0, 0.0, 0.0),
            max_point=(0.08, 0.08, 0.08),
        )
        self.assertEqual(bounded_startup_buffer(short, 5), 3)
        wide = SimpleNamespace(
            charge_shape="Sphere",
            mass_kg=1.0,
            rho_charge=1630.0,
            cell_size=0.05,
            charge_center=(0.0, 0.0, 0.0),
            min_point=(-2.0, -2.0, -2.0),
            max_point=(2.0, 2.0, 2.0),
        )
        self.assertEqual(bounded_startup_buffer(wide, 5), 5)
        on_wall = SimpleNamespace(
            charge_shape="Hemisphere",
            mass_kg=1.0,
            rho_charge=1630.0,
            cell_size=0.05,
            charge_center=(0.0, 0.0, 0.0),
            min_point=(-2.0, -2.0, 0.0),
            max_point=(2.0, 2.0, 2.0),
        )
        self.assertEqual(bounded_startup_buffer(on_wall, 5), 5)


if __name__ == "__main__":
    unittest.main()
