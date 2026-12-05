"""Acceptance checks for the Stage 2 front tag and the saved 3D resume.

These fixtures do not start a solver. They check that a known ordering
error, a coverage violation, and a missing resume each fail.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest

DOCS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "reliability-capability-2026-11")
sys.path.insert(0, DOCS)

from stage2_front_between import (  # noqa: E402
    cell_count_cross_check,
    coverage_result,
    parse_solved_steps,
)
from stage2_hemi3d_verify import verify_case  # noqa: E402


LOG = """
Time = 1e-05
ExecutionTime = 1 s  ClockTime = 1 s
Refined from 5587 to 6202 cells.
Unrefined from 6202 to 5587 cells.
Courant Number Mean/Max = 0.1, 0.5
deltaT = 1e-08
Time = 1.0001e-05
ExecutionTime = 2 s  ClockTime = 2 s
Courant Number Mean/Max = 0.1, 0.5
deltaT = 1e-08
Time = 1.0002e-05
ExecutionTime = 3 s  ClockTime = 3 s
End
"""


class FrontOrderingTests(unittest.TestCase):
    def test_refiner_line_belongs_to_the_following_written_time(self):
        parsed = parse_solved_steps(LOG)
        by_time = {step["time_s"]: step for step in parsed["steps"]}
        self.assertFalse(by_time[1e-05]["mesh_updated"])
        self.assertTrue(by_time[1.0001e-05]["mesh_updated"])
        self.assertFalse(by_time[1.0002e-05]["mesh_updated"])
        self.assertEqual(
            by_time[1.0001e-05]["update_lines"],
            [
                "Refined from 5587 to 6202 cells.",
                "Unrefined from 6202 to 5587 cells.",
            ],
        )
        self.assertFalse(parsed["trailing_update"])

    def test_unchanged_count_can_still_be_an_update(self):
        rows = [
            {"time_s": 1e-05, "cells": 5587, "mesh_updated": False, "update_lines": []},
            {
                "time_s": 1.0001e-05,
                "cells": 5587,
                "mesh_updated": True,
                "update_lines": [
                    "Refined from 5587 to 6202 cells.",
                    "Unrefined from 6202 to 5587 cells.",
                ],
            },
        ]
        check = cell_count_cross_check(rows)
        self.assertTrue(check["ok"])
        self.assertEqual(check["cell_count_changes"], 0)
        self.assertEqual(check["updates_with_unchanged_count"], [1.0001e-05])

    def test_cell_count_change_on_an_untagged_row_fails(self):
        rows = [
            {"time_s": 1e-05, "cells": 10, "mesh_updated": True, "update_lines": ["Refined from 8 to 10 cells."]},
            {"time_s": 1.1e-05, "cells": 12, "mesh_updated": False, "update_lines": []},
        ]
        check = cell_count_cross_check(rows)
        self.assertFalse(check["ok"])
        self.assertEqual(check["changes_without_update_tag"][0]["cells"], 12)

    def test_logged_destination_must_match_the_written_count(self):
        rows = [
            {
                "time_s": 1e-05,
                "cells": 10,
                "mesh_updated": True,
                "update_lines": ["Unrefined from 12 to 9 cells."],
            }
        ]
        self.assertFalse(cell_count_cross_check(rows)["ok"])

    def test_coverage_violation_fails_after_a_complete_analysis(self):
        measure = _clean_measure()
        measure["sectors"]["ground"]["outside_between"] = 1
        result = coverage_result(measure)
        self.assertTrue(result["analysis_complete"])
        self.assertTrue(result["evidence_sufficient"])
        self.assertTrue(result["coverage_violation"])
        self.assertFalse(result["criterion_passed"])

    def test_missing_log_ending_is_insufficient_evidence(self):
        measure = _clean_measure()
        measure["log_has_end"] = False
        result = coverage_result(measure)
        self.assertTrue(result["analysis_complete"])
        self.assertFalse(result["evidence_sufficient"])
        self.assertFalse(result["coverage_violation"])
        self.assertFalse(result["criterion_passed"])


class ResumeEvidenceTests(unittest.TestCase):
    def test_saved_resume_passes_and_a_removed_log_does_not(self):
        case = _resume_case()
        try:
            passed = verify_case(case)
            self.assertTrue(passed["analysis_complete"])
            self.assertTrue(passed["criterion_passed"])
            os.remove(os.path.join(case, "log.blastFoam"))
            failed = verify_case(case)
            self.assertFalse(failed["analysis_complete"])
            self.assertFalse(failed["criterion_passed"])
            self.assertFalse(failed["ok"])
        finally:
            shutil.rmtree(case)

    def test_one_solver_invocation_is_not_a_resume(self):
        case = _resume_case()
        try:
            path = os.path.join(case, "log.blastFoam")
            with open(path, encoding="utf-8") as handle:
                text = handle.read().split("Exec   : blastFoam", 1)[0]
            text += "Exec   : blastFoam\nCreate mesh for time = 0\nEnd\n"
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            report = verify_case(case)
            self.assertTrue(report["analysis_complete"])
            self.assertEqual(report["solver_invocations"], 1)
            self.assertFalse(report["criterion_passed"])
        finally:
            shutil.rmtree(case)

    def test_fatal_error_fails_the_criterion(self):
        case = _resume_case()
        try:
            path = os.path.join(case, "log.blastFoam")
            with open(path, "a", encoding="utf-8") as handle:
                handle.write("FOAM FATAL ERROR\n")
            report = verify_case(case)
            self.assertTrue(report["analysis_complete"])
            self.assertFalse(report["criterion_passed"])
        finally:
            shutil.rmtree(case)


def _clean_measure():
    sector = {
        "steps": 4,
        "between": 3,
        "update_steps": 1,
        "outside_between": 0,
        "outside_update": 0,
        "min_lead_between": 0.1,
        "min_lead_update": 0.1,
    }
    return {
        "saved_steps_in_window": 4,
        "log_has_end": True,
        "log_has_fatal": False,
        "trailing_update": False,
        "unmatched_times": [],
        "cross_check": {"ok": True},
        "sectors": {name: dict(sector) for name in ("ground", "axis", "mid")},
    }


def _resume_case():
    case = tempfile.mkdtemp(prefix="stage2-resume-")
    os.makedirs(os.path.join(case, "system"))
    os.makedirs(os.path.join(case, "1.56765509643e-05"))
    os.makedirs(os.path.join(case, "1.59697484791e-05"))
    with open(os.path.join(case, "system", "setFieldsDict"), "w", encoding="utf-8") as handle:
        handle.write("hemisphericalMassToCell\n{\nnormal (0 0 1);\n}\n")
    with open(os.path.join(case, "log.initialize"), "w", encoding="utf-8") as handle:
        handle.write("Selected 604 cells\nSet volume of cell: 0.000604\n")
    with open(os.path.join(case, "log.blastFoam"), "w", encoding="utf-8") as handle:
        handle.write(
            "Exec   : blastFoam\nCreate mesh for time = 0\nEnd\n"
            "Exec   : blastFoam\nCreate mesh for time = 1.56765509643e-05\nEnd\n"
        )
    return case


if __name__ == "__main__":
    unittest.main()
