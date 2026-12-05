"""Conservation, surface-load export, and burst-panel dictionary checks."""
import os
import tempfile
import unittest

import numpy as np

from validation.burst_panel import create_baffles_dict, criterion_description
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


if __name__ == "__main__":
    unittest.main()
