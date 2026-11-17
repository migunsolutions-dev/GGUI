"""HOB extraction, UFC N/A hook, and Rankine–Hugoniot helpers."""
from __future__ import annotations

import unittest

import numpy as np

from validation import hob as hob_engine
from validation import rankine_hugoniot as rh
from validation import ufc_hob


class HobExtractionTests(unittest.TestCase):
    def test_kink_is_reported_as_triple_point(self):
        r = []
        z = []
        p = []
        for zi in np.linspace(0.0, 1.0, 40):
            front = 0.4 if zi < 0.35 else 0.4 + 1.6 * (zi - 0.35)
            for ri in np.linspace(0.0, 1.2, 40):
                r.append(ri)
                z.append(zi)
                p.append(2.0e5 if ri <= front else 1.01325e5)
        fronts = hob_engine.extract_fronts(r, z, p, z_ground=0.0, charge_z=0.8)
        self.assertGreater(fronts.grad_mag.max(), 0.0)
        self.assertTrue(np.isfinite(fronts.r_shock).any())
        self.assertIsNotNone(fronts.triple_point)
        self.assertAlmostEqual(fronts.triple_point[1], 0.35, delta=0.08)
        self.assertGreater(fronts.mach_stem_height, 0.2)

    def test_circular_incident_shock_has_no_triple_point(self):
        r = []
        z = []
        p = []
        hob = 1.0
        radius = 1.0
        for zi in np.linspace(0.0, 2.0, 50):
            for ri in np.linspace(0.0, 1.3, 50):
                r.append(ri)
                z.append(zi)
                p.append(2.0e5 if (ri ** 2 + (zi - hob) ** 2) ** 0.5 <= radius else 1.01325e5)
        fronts = hob_engine.extract_fronts(r, z, p, z_ground=0.0, charge_z=hob)
        self.assertTrue(np.isfinite(fronts.r_shock).any())
        self.assertIsNone(fronts.triple_point)
        self.assertEqual(fronts.reason, hob_engine.NO_TRIPLE_POINT_YET)

    def test_insufficient_samples_return_reason_without_raising(self):
        fronts = hob_engine.extract_fronts([0.0, 1.0], [0.0, 1.0], [101325.0, 101325.0])
        self.assertIsNone(fronts.triple_point)
        self.assertEqual(fronts.reason, hob_engine.INSUFFICIENT_HOB_SAMPLES)
        self.assertEqual(fronts.r.size, 0)

    def test_open_ground_is_incompatible_with_reflection(self):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            zero = os.path.join(td, "0")
            os.makedirs(zero)
            with open(os.path.join(zero, "U"), "w", encoding="utf-8") as handle:
                handle.write(
                    "boundaryField\n{\n"
                    "    ground { type zeroGradient; }\n"
                    "    outerRadius { type zeroGradient; }\n"
                    "}\n"
                )
            ok, reason = hob_engine.ground_reflection_compatible(td)
            self.assertFalse(ok)
            self.assertIn("reflecting", reason.lower())
            with open(os.path.join(td, "case_2d.json"), "w", encoding="utf-8") as handle:
                handle.write('{"bottom_boundary": "Open"}\n')
            ok, reason = hob_engine.ground_reflection_compatible(td)
            self.assertFalse(ok)

    def test_slip_ground_is_compatible(self):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            zero = os.path.join(td, "0")
            os.makedirs(zero)
            with open(os.path.join(zero, "U"), "w", encoding="utf-8") as handle:
                handle.write(
                    "boundaryField\n{\n"
                    "    ground { type slip; }\n"
                    "}\n"
                )
            ok, reason = hob_engine.ground_reflection_compatible(td)
            self.assertTrue(ok)
            self.assertEqual(reason, "")

    def test_weak_field_does_not_invent_tp(self):
        r = np.linspace(0, 1, 20)
        z = np.linspace(0, 1, 20)
        rr, zz = np.meshgrid(r, z)
        fronts = hob_engine.extract_fronts(rr.ravel(), zz.ravel(), np.full(rr.size, 101325.0))
        self.assertIsNone(fronts.triple_point)
        self.assertTrue(fronts.reason)

    def test_image_source_is_geometry_only(self):
        t = hob_engine.image_source_reflected_arrival(
            source_xyz=(0.0, 0.0, 0.5),
            observer_xyz=(1.0, 0.0, 0.1),
            z_ground=0.0,
            shock_speed=400.0,
        )
        self.assertGreater(t, 0.0)

    def test_3d_section_keeps_xz_or_yz_only(self):
        from validation.spatial import load_pressure_rz
        import tempfile
        import os

        with tempfile.TemporaryDirectory() as td:
            tdir = os.path.join(td, "0")
            os.makedirs(tdir)
            # Minimal nonuniform lists: 4 cells, two on X-Z (y=0), two off-plane.
            centres = """internalField nonuniform List<vector> 4
(
(1 0 0.1)
(2 0 0.2)
(1 5 0.1)
(2 5 0.2)
);
"""
            field = """internalField nonuniform List<scalar> 4
(
101325
201325
301325
401325
);
"""
            with open(os.path.join(tdir, "C"), "w", encoding="utf-8") as handle:
                handle.write(centres)
            with open(os.path.join(tdir, "p"), "w", encoding="utf-8") as handle:
                handle.write(field)
            r, z, p, err = load_pressure_rz(td, "0", "p", plane="X-Z", origin=(0.0, 0.0, 0.0))
            self.assertEqual(err, "")
            self.assertEqual(len(r), 2)
            self.assertTrue(np.allclose(sorted(p), [101325.0, 201325.0]))

    def test_static_mesh_inherits_time_zero_centres(self):
        from validation.spatial import load_pressure_rz
        import tempfile
        import os

        with tempfile.TemporaryDirectory() as td:
            for label in ("0", "0.00224"):
                os.makedirs(os.path.join(td, label))
            centres = """internalField nonuniform List<vector> 8
(
(0.1 0.1 0)
(0.3 0.1 0)
(0.5 0.1 0)
(0.7 0.1 0)
(0.1 0.3 0)
(0.3 0.3 0)
(0.5 0.3 0)
(0.7 0.3 0)
);
"""
            field = """internalField nonuniform List<scalar> 8
(
2e5 2e5 1e5 1e5
2e5 2e5 1e5 1e5
);
"""
            with open(os.path.join(td, "0", "C"), "w", encoding="utf-8") as handle:
                handle.write(centres)
            with open(os.path.join(td, "0", "p"), "w", encoding="utf-8") as handle:
                handle.write(field)
            with open(os.path.join(td, "0.00224", "p"), "w", encoding="utf-8") as handle:
                handle.write(field)
            r, z, p, err = load_pressure_rz(td, "0.00224", "p")
            self.assertEqual(err, "")
            self.assertEqual(len(r), 8)
            self.assertTrue(np.allclose(sorted(z), [0.1, 0.1, 0.1, 0.1, 0.3, 0.3, 0.3, 0.3]))

    def test_amr_time_does_not_reuse_time_zero_centres(self):
        from validation.spatial import load_pressure_rz
        import tempfile
        import os

        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "0"))
            later = os.path.join(td, "0.1")
            os.makedirs(os.path.join(later, "polyMesh"))
            with open(os.path.join(td, "0", "C"), "w", encoding="utf-8") as handle:
                handle.write(
                    "internalField nonuniform List<vector> 2\n(\n(0 0 0)\n(1 0 0)\n);\n"
                )
            with open(os.path.join(later, "p"), "w", encoding="utf-8") as handle:
                handle.write("internalField nonuniform List<scalar> 4\n(\n1 2 3 4\n);\n")
            with open(os.path.join(later, "polyMesh", "owner"), "w", encoding="utf-8") as handle:
                handle.write("4\n(\n0 1 2 3\n);\n")
            r, z, p, err = load_pressure_rz(td, "0.1", "p")
            self.assertIsNone(r)
            self.assertIn("refusing to plot an older mesh", err)

    def test_uniform_field_expands_to_mesh_cells(self):
        from validation.spatial import load_pressure_rz
        import tempfile
        import os

        with tempfile.TemporaryDirectory() as td:
            zero = os.path.join(td, "0")
            os.makedirs(zero)
            with open(os.path.join(zero, "C"), "w", encoding="utf-8") as handle:
                handle.write(
                    "internalField nonuniform List<vector> 8\n(\n"
                    "(0.1 0.1 0)\n(0.3 0.1 0)\n(0.5 0.1 0)\n(0.7 0.1 0)\n"
                    "(0.1 0.3 0)\n(0.3 0.3 0)\n(0.5 0.3 0)\n(0.7 0.3 0)\n);\n"
                )
            with open(os.path.join(zero, "p"), "w", encoding="utf-8") as handle:
                handle.write("internalField uniform 101325;\n")
            r, z, p, err = load_pressure_rz(td, "0", "p")
            self.assertEqual(err, "")
            self.assertEqual(len(p), 8)
            self.assertTrue(np.allclose(p, 101325.0))

    def test_density_falls_back_to_rho_air(self):
        from validation.spatial import load_pressure_rz
        import tempfile
        import os

        with tempfile.TemporaryDirectory() as td:
            zero = os.path.join(td, "0")
            os.makedirs(zero)
            with open(os.path.join(zero, "C"), "w", encoding="utf-8") as handle:
                handle.write(
                    "internalField nonuniform List<vector> 8\n(\n"
                    "(0.1 0.1 0)\n(0.3 0.1 0)\n(0.5 0.1 0)\n(0.7 0.1 0)\n"
                    "(0.1 0.3 0)\n(0.3 0.3 0)\n(0.5 0.3 0)\n(0.7 0.3 0)\n);\n"
                )
            with open(os.path.join(zero, "rho.air"), "w", encoding="utf-8") as handle:
                handle.write("internalField nonuniform List<scalar> 8\n(\n1.2 1.2 1.1 1.1 1.2 1.2 1.1 1.1\n);\n")
            r, z, rho, err = load_pressure_rz(td, "0", "rho")
            self.assertEqual(err, "")
            self.assertEqual(len(rho), 8)
            self.assertGreater(float(np.max(rho)), 1.15)

    def test_structured_edges_match_cell_count(self):
        from validation.spatial import structured_cell_edges

        r = np.array([[0.1, 0.3], [0.1, 0.3]])
        z = np.array([[0.1, 0.1], [0.3, 0.3]])
        re, ze = structured_cell_edges(r, z)
        self.assertEqual(re.shape, (3, 3))
        self.assertEqual(ze.shape, (3, 3))

    def test_ufc_requires_hob_and_mass(self):
        ev = ufc_hob.lookup_mach_stem_height(2.0)
        self.assertIsNone(ev.hm_m)
        self.assertIn("UFC 3-340-02", ev.unavailable_reason)
        self.assertTrue(ufc_hob.UFC_HOB_PROVENANCE.populated)
        self.assertEqual(ufc_hob.UFC_HOB_PROVENANCE.figure_or_table, "Figure 2-13")
        self.assertEqual(ufc_hob.reference_curve(), ((), ()))


class RankineHugoniotTests(unittest.TestCase):
    def test_normal_shock_mach_two(self):
        a1 = (1.4 * 101325.0 / 1.225) ** 0.5
        shock = rh.normal_shock(
            shock_speed=2.0 * a1, p1=101325.0, rho1=1.225, t1=288.15, gamma=1.4
        )
        self.assertIsNotNone(shock.mach)
        self.assertAlmostEqual(shock.mach, 2.0, places=5)
        self.assertGreater(shock.p2, shock.p1)
        self.assertGreater(shock.rho2, shock.rho1)

    def test_subsonic_is_unavailable(self):
        shock = rh.normal_shock(shock_speed=10.0, p1=101325.0, rho1=1.225)
        self.assertIsNone(shock.p2)
        self.assertIn("not greater than 1", shock.unavailable_reason)

    def test_oblique_weak_root(self):
        obl = rh.regular_oblique_shock(mach1=3.0, theta_deg=10.0)
        self.assertIsNotNone(obl.beta_deg)
        self.assertGreater(obl.beta_deg, 10.0)
        self.assertGreater(obl.p2_over_p1, 1.0)

    def test_normal_component(self):
        self.assertAlmostEqual(rh.normal_component((3.0, 4.0, 0.0), (0.0, 1.0, 0.0)), 4.0)


if __name__ == "__main__":
    unittest.main()
