"""Transfer extent is the source configured domain, never a mapped-radius override."""
from __future__ import annotations

import json
import os
import tempfile
import unittest

from remap_extent import (
    CLARIFY_SOURCE_DOMAIN,
    RADIUS_POLICY,
    configured_domain_extent_2d,
    configured_domain_radius_1d,
    destination_2d_coverage_error,
    destination_3d_coverage_error,
    transfer_limit_notes,
)
from remap_handoff_1d import leading_primary_front_radius_m, write_handoff_metadata
from remap_snapshot_1d import write_snapshot


class SourceDomainExtentTests(unittest.TestCase):
    def test_policy_is_source_configured_domain(self):
        self.assertEqual(RADIUS_POLICY, "source_configured_domain")

    def test_reads_configured_domain_not_stop_or_padding(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "case_1d.json"), "w", encoding="utf-8") as handle:
                json.dump({"radius": 1.5}, handle)
            write_handoff_metadata(
                td,
                {
                    "configured_domain_radius_m": 1.5,
                    "requested_stop_radius_m": 0.8,
                    "handoff_radius_m": 0.695,
                    "field_r_max_m": 1.65,
                },
            )
            extent = configured_domain_radius_1d(td)
            self.assertTrue(extent.ok)
            self.assertAlmostEqual(extent.radius_m, 1.5)
            notes = " ".join(transfer_limit_notes(td))
            self.assertIn("1.5", notes)
            self.assertIn("0.8", notes)
            self.assertIn("1.65", notes)
            self.assertIn("padding", notes.lower())

    def test_remap_no_uses_configured_domain_when_recorded(self):
        with tempfile.TemporaryDirectory() as td:
            with open(
                os.path.join(td, "ggui_1d_run_completion.json"),
                "w",
                encoding="utf-8",
            ) as handle:
                json.dump(
                    {
                        "remap_for_2d": False,
                        "configured_domain_radius_m": 1.5,
                        "requested_stop_radius_m": 1.5,
                    },
                    handle,
                )
            extent = configured_domain_radius_1d(td)
            self.assertTrue(extent.ok)
            self.assertAlmostEqual(extent.radius_m, 1.5)

    def test_missing_metadata_requests_clarification(self):
        with tempfile.TemporaryDirectory() as td:
            extent = configured_domain_radius_1d(td)
            self.assertFalse(extent.ok)
            self.assertTrue(extent.needs_clarification)
            self.assertIn("missing", extent.message.lower())
            self.assertEqual(extent.message, CLARIFY_SOURCE_DOMAIN)

    def test_legacy_remap_radius_is_recovered(self):
        with tempfile.TemporaryDirectory() as td:
            write_handoff_metadata(td, {"remap_radius_m": 0.6, "handoff_radius_m": 0.5})
            extent = configured_domain_radius_1d(td)
            self.assertTrue(extent.ok)
            self.assertAlmostEqual(extent.radius_m, 0.6)
            self.assertIn("legacy", extent.message.lower())

    def test_2d_radial_extent_from_case_json(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "case_2d.json"), "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "radius": 2.0,
                        "height": 3.0,
                        "domain": {"effective_radius": 2.0, "effective_height": 3.0},
                    },
                    handle,
                )
            extent = configured_domain_extent_2d(td)
            self.assertTrue(extent.ok)
            self.assertAlmostEqual(extent.radius_m, 2.0)
            self.assertAlmostEqual(extent.height_m, 3.0)

    def test_destination_2d_too_small_is_explained(self):
        err = destination_2d_coverage_error(
            domain_radius_m=0.4,
            domain_height_m=0.5,
            hob_m=0.5,
            source_radius_m=1.5,
        )
        self.assertIsNotNone(err)
        self.assertIn("will not be clipped", err.lower())
        self.assertIn("1.5", err)
        self.assertIsNone(
            destination_2d_coverage_error(
                domain_radius_m=2.0,
                domain_height_m=3.0,
                hob_m=0.5,
                source_radius_m=1.5,
            )
        )

    def test_undersized_2d_destination_blocks_validation(self):
        from axisymmetric_2d import REMAP_SOURCE, validate_case_inputs_2d
        from models_2d import CaseInputs2D, MappingSource2D

        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "case_1d.json"), "w", encoding="utf-8") as handle:
                json.dump({"radius": 1.5}, handle)
            result = validate_case_inputs_2d(
                CaseInputs2D(
                    radius=0.4,
                    height=0.5,
                    height_of_burst=0.5,
                    initialization_source=REMAP_SOURCE,
                    mapping=MappingSource2D(case_path=td),
                )
            )
            self.assertFalse(result.valid)
            self.assertTrue(
                any("will not be clipped" in err.lower() for err in result.errors)
            )

    def test_destination_3d_too_small_is_explained(self):
        err = destination_3d_coverage_error(
            min_point=(0.0, 0.0, 0.0),
            max_point=(1.0, 1.0, 1.0),
            origin=(0.5, 0.5, 0.5),
            source_radius_m=1.5,
        )
        self.assertIsNotNone(err)
        self.assertIn("will not be clipped", err.lower())
        self.assertIsNone(
            destination_3d_coverage_error(
                min_point=(-2.0, -2.0, -2.0),
                max_point=(2.0, 2.0, 2.0),
                origin=(0.0, 0.0, 0.0),
                source_radius_m=1.5,
            )
        )


class TransferPathTests(unittest.TestCase):
    def test_1d_to_2d_keeps_source_domain_and_does_not_clip_front(self):
        import numpy as np
        from axisymmetric_2d import REMAP_SOURCE, validate_case_inputs_2d
        from models_2d import CaseInputs2D, MappingSource2D
        from remap_fields_2d import map_scalar_profile

        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "src1d")
            os.makedirs(src)
            with open(os.path.join(src, "case_1d.json"), "w", encoding="utf-8") as handle:
                json.dump({"radius": 1.5}, handle)
            write_handoff_metadata(
                src,
                {
                    "configured_domain_radius_m": 1.5,
                    "requested_stop_radius_m": 1.2,
                    "handoff_radius_m": 1.095,
                },
            )
            r_1d = np.array([0.2, 0.6, 0.9, 1.4, 1.65])
            p_1d = np.array([4.0e6, 8.0e5, 3.0e5, 1.2e5, 1.01325e5])
            p_amb = 1.01325e5
            p = map_scalar_profile(
                np.array([0.9, 1.4, 1.6]),
                np.array([0.5, 0.5, 0.5]),
                0.5,
                r_1d,
                p_1d,
                mapped_radius=configured_domain_radius_1d(src).radius_m,
                ambient=p_amb,
            )
            self.assertGreater(p[0], 2.0 * p_amb)
            self.assertGreater(p[1], p_amb)
            self.assertAlmostEqual(p[2], p_amb)
            result = validate_case_inputs_2d(
                CaseInputs2D(
                    radius=2.0,
                    height=3.0,
                    height_of_burst=0.5,
                    initialization_source=REMAP_SOURCE,
                    mapping=MappingSource2D(case_path=src),
                )
            )
            self.assertTrue(result.valid, result.errors)

    def test_1d_to_3d_supported_2d_to_3d_is_not(self):
        from remap_capabilities import REMAP_2D_TO_3D_SUPPORTED, require_supported_remap

        self.assertFalse(REMAP_2D_TO_3D_SUPPORTED)
        require_supported_remap("1D", "JWL_DETONATION", "3D")
        with self.assertRaises(ValueError) as ctx:
            require_supported_remap("2D", "JWL_DETONATION", "3D")
        self.assertIn("2D", str(ctx.exception))
        self.assertIn("not supported", str(ctx.exception).lower())

    def test_legacy_snapshot_without_domain_asks_for_clarification(self):
        with tempfile.TemporaryDirectory() as td:
            with open(
                os.path.join(td, "ggui_remap_snapshot_1d.json"),
                "w",
                encoding="utf-8",
            ) as handle:
                json.dump(
                    {
                        "field_r_max_m": 0.217,
                        "remap_radius_m": None,
                        "source_physical_time": 1e-7,
                    },
                    handle,
                )
            extent = configured_domain_radius_1d(td)
            self.assertFalse(extent.ok)
            self.assertTrue(extent.needs_clarification)


class LeadingFrontAuditTests(unittest.TestCase):
    def test_front_is_outermost_primary_shock_not_pressure_peak(self):
        p_atm = 101325.0
        r = (0.10, 0.40, 0.90, 1.20)
        p = (4.0e6, 8.0e5, 3.0 * p_atm, p_atm)
        front = leading_primary_front_radius_m(r, p, p_atm)
        self.assertAlmostEqual(front, 0.90)
        self.assertNotAlmostEqual(front, 0.10)

    def test_snapshot_records_front_inside_stop(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as td:
            with open(
                os.path.join(td, "ggui_1d_run_completion.json"),
                "w",
                encoding="utf-8",
            ) as handle:
                json.dump(
                    {
                        "requested_stop_radius_m": 1.0,
                        "handoff_radius_m": 0.895,
                        "configured_domain_radius_m": 1.5,
                        "p_atm": 101325.0,
                    },
                    handle,
                )
            r = np.array([0.1, 0.4, 0.8, 1.2, 1.5])
            p = np.array([4e6, 8e5, 3e5, 101325.0, 101325.0])
            meta = write_snapshot(
                td,
                {
                    "r": r,
                    "p": p,
                    "T": np.full(5, 300.0),
                    "U_mag": np.zeros(5),
                    "rho.air": np.ones(5),
                    "rho.c4": np.zeros(5),
                    "alpha.c4": np.zeros(5),
                },
                physical_time=0.001,
            )
            self.assertAlmostEqual(meta["leading_front_radius_m"], 0.8)
            self.assertTrue(meta["front_inside_stop_radius"])
            self.assertTrue(meta["pre_arrival_ok"])
            self.assertAlmostEqual(meta["configured_domain_radius_m"], 1.5)


if __name__ == "__main__":
    unittest.main()
