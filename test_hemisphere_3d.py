"""3D hemisphere stays on one reflecting face and does not fill a full ball."""
from __future__ import annotations

import json
import math
import os
import tempfile
import unittest

from generator_3d import Generator3D
from initialization_plan import build_initialization_plan
from physical_charge_geometry import hemisphere_ground_face, physical_charge_geometry
from project_io import build_project, read_project, write_project_atomic
from test_3d_correctness import case


def hemisphere(**overrides):
    values = dict(
        charge_shape="Hemisphere",
        charge_center=(0.1, 0.1, 0.0),
        min_point=(0.0, 0.0, 0.0),
        max_point=(0.4, 0.4, 0.4),
        cell_size=0.05,
        mass_kg=1.0,
        rho_charge=1630.0,
        boundaries={"minZ": "Reflecting"},
        charge_outer_refine_enable=False,
        charge_seed_mode="Off",
        enable_dyn_refine=False,
    )
    values.update(overrides)
    return case(**values)


class HemisphereGroundTests(unittest.TestCase):
    def test_centre_must_lie_on_one_reflecting_face(self):
        with self.assertRaises(ValueError):
            hemisphere_ground_face(case(charge_shape="Hemisphere"))
        with self.assertRaises(ValueError):
            hemisphere_ground_face(
                hemisphere(boundaries={"minZ": "Transmitting"})
            )
        face, normal = hemisphere_ground_face(hemisphere())
        self.assertEqual(face, "minZ")
        self.assertEqual(normal, (0.0, 0.0, 1.0))

    def test_fixed_mesh_writes_half_space_selector_without_refining(self):
        inputs = hemisphere()
        radius = physical_charge_geometry(inputs).radius_m
        volume = inputs.mass_kg / inputs.rho_charge
        sphere_radius = (3.0 * volume / (4.0 * math.pi)) ** (1.0 / 3.0)
        plan = build_initialization_plan(inputs)
        self.assertEqual(plan.command, "setRefinedFields -noRefine")
        self.assertFalse(plan.performs_internal_refinement)
        with tempfile.TemporaryDirectory() as directory:
            case_dir = Generator3D(directory).generate("hemi", inputs)
            fields = open(os.path.join(case_dir, "system", "setFieldsDict"), encoding="utf-8").read()
            allrun = open(os.path.join(case_dir, "Allrun"), encoding="utf-8").read()
            region = json.load(open(os.path.join(case_dir, "case_charge_region.json"), encoding="utf-8"))
            block = open(os.path.join(case_dir, "system", "blockMeshDict"), encoding="utf-8").read()
        self.assertIn("hemisphericalMassToCell", fields)
        self.assertNotIn("\nsphericalMassToCell", fields)
        self.assertNotIn(" sphericalMassToCell", fields)
        self.assertIn("normal (0 0 1);", fields)
        self.assertNotIn("refineInternal", fields)
        self.assertNotIn(f"radius {sphere_radius:.6g};", fields)
        self.assertIn("setRefinedFields -noRefine > log.setRefinedFields", allrun)
        self.assertEqual(region["shape"], "Hemisphere")
        self.assertEqual(region["normal"], [0.0, 0.0, 1.0])
        self.assertAlmostEqual(region["radius"], radius, places=8)
        self.assertIn("minZ", block)
        self.assertIn("type wall;", block)

    def test_seeded_mesh_keeps_the_half_space_normal_on_the_backup(self):
        inputs = hemisphere(
            enable_dyn_refine=True,
            charge_seed_mode="Manual",
            charge_refinement_level=2,
            charge_outer_refine_enable=True,
        )
        plan = build_initialization_plan(inputs)
        self.assertEqual(plan.command, "setRefinedFields")
        self.assertTrue(plan.performs_internal_refinement)
        with tempfile.TemporaryDirectory() as directory:
            case_dir = Generator3D(directory).generate("hemi_seed", inputs)
            fields = open(os.path.join(case_dir, "system", "setFieldsDict"), encoding="utf-8").read()
            snappy = open(os.path.join(case_dir, "system", "snappyHexMeshDict"), encoding="utf-8").read()
            allrun = open(os.path.join(case_dir, "Allrun"), encoding="utf-8").read()
        self.assertIn("refineInternal yes;", fields)
        self.assertIn("level 2;", fields)
        self.assertEqual(fields.count("normal (0 0 1);"), 2)
        self.assertIn("type searchableBox;", snappy)
        self.assertNotIn("searchableSphere", snappy)
        self.assertIn("setRefinedFields > log.setRefinedFields", allrun)
        self.assertNotIn("setRefinedFields -noRefine", allrun)

    def test_save_reopen_keeps_hemisphere(self):
        inputs = hemisphere()
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "hemi.ggui.json")
            write_project_atomic(
                path,
                build_project(inputs, probes={"probes": []}, gui_state={"sections": []}),
            )
            loaded = read_project(path)["inputs"]
        self.assertEqual(loaded.charge_shape, "Hemisphere")
        self.assertAlmostEqual(loaded.rho_charge, 1630.0)
        self.assertEqual(tuple(loaded.charge_center), (0.1, 0.1, 0.0))
        self.assertEqual(loaded.boundaries.get("minZ"), "Reflecting")


if __name__ == "__main__":
    unittest.main()
