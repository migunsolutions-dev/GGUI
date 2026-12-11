"""Numerical diagnostics from logs, checkMesh, and output options."""
from __future__ import annotations

import os
import tempfile
import unittest

from output_options import OutputFileOptions
from validation import numerical as numerical_engine


class LogParseTests(unittest.TestCase):
    def test_parses_courant_deltat_and_refine(self):
        text = """
Time = 0.001
deltaT = 1e-6
Courant Number mean: 0.1 max: 0.4
Refined from 1000 to 1800 cells
ExecutionTime = 12.5 s  ClockTime = 13 s
End
"""
        parsed = numerical_engine.parse_solver_log(text)
        self.assertEqual(parsed["times"], [0.001])
        self.assertEqual(parsed["delta_t"], [1e-6])
        self.assertEqual(parsed["courant_max"], [0.4])
        self.assertEqual(parsed["refine_events"], 1)
        self.assertTrue(parsed["completed"])
        self.assertFalse(parsed["foam_fatal"])

    def test_fatal_and_fpe_flags(self):
        parsed = numerical_engine.parse_solver_log("FOAM FATAL ERROR\nfloating point exception\n")
        self.assertTrue(parsed["foam_fatal"])
        self.assertTrue(parsed["fpe"])

    def test_sigfpe_banner_is_not_a_crash(self):
        parsed = numerical_engine.parse_solver_log(
            "sigFpe : Enabling floating point exception trapping (FOAM_SIGFPE).\n"
            "Time = 0.001\nEnd\n"
        )
        self.assertFalse(parsed["fpe"])
        self.assertTrue(parsed["completed"])

    def test_blastfoam_courant_mean_max_format(self):
        parsed = numerical_engine.parse_solver_log(
            "Time = 0.001\n"
            "deltaT = 1e-6\n"
            "Courant Number Mean/Max = 0.00078646510724, 0.0050246011046\n"
            "End\n"
        )
        self.assertEqual(parsed["courant_max"], [0.0050246011046])

    def test_execution_time_without_footer_is_not_completion(self):
        parsed = numerical_engine.parse_solver_log(
            "Time = 1\nExecutionTime = 1 s  ClockTime = 1 s\n"
        )
        self.assertFalse(parsed["completed"])
        self.assertEqual(parsed["cpu_time_s"], 1.0)

    def test_endtime_word_is_not_a_footer(self):
        parsed = numerical_engine.parse_solver_log("endTime 1;\nTime = 1\n")
        self.assertFalse(parsed["completed"])
        self.assertFalse(numerical_engine.parse_solver_log("the end of the log\n")["completed"])

    def test_standalone_end_and_finalising_are_completion(self):
        self.assertTrue(numerical_engine.parse_solver_log("Time = 1\nEnd\n")["completed"])
        self.assertTrue(
            numerical_engine.parse_solver_log("Finalising parallel run\n")["completed"]
        )

    def test_fatal_overrides_an_end_line(self):
        parsed = numerical_engine.parse_solver_log("FOAM FATAL ERROR\nEnd\n")
        self.assertTrue(parsed["foam_fatal"])
        self.assertFalse(parsed["completed"])

    def test_mesh_events_use_the_preceding_time(self):
        parsed = numerical_engine.parse_solver_log(
            "Time = 1\n"
            "Time = 3\n"
            "Refined from 10 to 20 cells\n"
            "Time = 4\n"
            "Unrefined from 20 to 12 cells\n"
        )
        self.assertEqual(parsed["cells_series"], [(3.0, 20), (4.0, 12)])
        self.assertEqual(parsed["refine_events"], 1)
        self.assertEqual(parsed["unrefine_events"], 1)

    def test_mesh_event_before_any_time_is_counted_but_not_dated(self):
        parsed = numerical_engine.parse_solver_log("Refined from 1 to 2 cells\nTime = 3\n")
        self.assertEqual(parsed["refine_events"], 1)
        self.assertEqual(parsed["cells_series"], [])


class ReportTests(unittest.TestCase):
    def test_missing_case_is_na_not_pass(self):
        report = numerical_engine.build_report("", dim="2d")
        self.assertEqual(report.run_status, "N/A")
        self.assertIsNone(report.foam_fatal)
        self.assertTrue(any("required validation data" in n for n in report.notes))
        self.assertIsNone(report.checkmesh_ok)

    def test_keep_times_off_is_not_missing(self):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "system"))
            opts = OutputFileOptions()
            opts.dim2d.output_remap_data = False
            rows = numerical_engine.completeness(
                td, dim="2d", options=opts, keep_openfoam_time_folders=False
            )
            mapped = dict(rows)
            self.assertIn("not requested (Keep OpenFOAM time folders = Off)", mapped["OpenFOAM time folders"])

    def test_report_reads_log(self):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "system"))
            with open(os.path.join(td, "system", "controlDict"), "w", encoding="utf-8") as handle:
                handle.write("maxCo 0.5;\nendTime 0.01;\nstartTime 0;\n")
            with open(os.path.join(td, "log.blastFoam"), "w", encoding="utf-8") as handle:
                handle.write("Time = 0.001\ndeltaT = 1e-6\nCourant Number mean: 0.1 max: 0.3\nEnd\n")
            with open(os.path.join(td, "log.checkMesh"), "w", encoding="utf-8") as handle:
                handle.write("nCells: 42\nMesh OK\n")
            report = numerical_engine.build_report(td, dim="2d", keep_openfoam_time_folders=True)
            self.assertEqual(report.run_status, "completed")
            self.assertFalse(report.foam_fatal)
            self.assertTrue(report.checkmesh_ok)
            self.assertEqual(report.n_cells, 42)
            self.assertAlmostEqual(report.max_co_configured, 0.5)
            self.assertEqual(report.courant.values, [0.3])

    def test_cell_count_from_mesh_when_checkmesh_absent(self):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "system"))
            os.makedirs(os.path.join(td, "constant", "polyMesh"))
            with open(os.path.join(td, "system", "controlDict"), "w", encoding="utf-8") as handle:
                handle.write("maxCo 0.4;\n")
            with open(os.path.join(td, "log.blastFoam"), "w", encoding="utf-8") as handle:
                handle.write("Time = 0.001\ndeltaT = 1e-6\nEnd\n")
            with open(os.path.join(td, "constant", "polyMesh", "owner"), "w", encoding="utf-8") as handle:
                handle.write("nCells: 40000\n")
            report = numerical_engine.build_report(td, dim="2d", keep_openfoam_time_folders=False)
            self.assertIsNone(report.checkmesh_ok)
            self.assertEqual(report.n_cells, 40000)

    def test_owner_face_list_is_not_a_cell_count(self):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "constant", "polyMesh"))
            with open(os.path.join(td, "log.blastFoam"), "w", encoding="utf-8") as handle:
                handle.write("Time = 1\n")
            with open(os.path.join(td, "constant", "polyMesh", "owner"), "w", encoding="utf-8") as handle:
                handle.write("\n6\n(\n0\n0\n0\n0\n0\n0\n)\n")
            report = numerical_engine.build_report(td, dim="1d")
            self.assertIsNone(report.n_cells)
            self.assertEqual(list(report.cells.values), [])
            self.assertTrue(any("nCells" in note for note in report.notes))


if __name__ == "__main__":
    unittest.main()
