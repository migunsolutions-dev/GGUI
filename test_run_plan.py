"""Run Plan comparison, reuse, and project compatibility."""
from __future__ import annotations

import os
import tempfile
import unittest

from run_plan import (
    MESH_AMR,
    MESH_FIXED,
    METRIC_IMPULSE,
    METRIC_PEAK,
    STATUS_COMPLETED,
    STATUS_REUSED,
    STATUS_STALE,
    PlanGauge,
    PlanRow,
    RunPlan,
    absolute_difference,
    apply_row_inputs,
    case_supports_row,
    comparison_kind,
    display_number,
    gauge_metric,
    mesh_fingerprint,
    note_settings_edit,
    percent_text,
    planned_min_cell_m,
    result_is_current,
    signed_percent,
)


def _plan() -> RunPlan:
    plan = RunPlan(
        stage="2D",
        base_inputs={"mass_kg": 1.0, "radius": 0.2, "height": 0.2, "p_atm": 101325.0},
        gauges=[PlanGauge("G1", 0.2, 0.0, 0.0), PlanGauge("G2", 0.0, 0.2, 0.0)],
        end_time_s=4.0e-5,
        p_atm=101325.0,
    )
    return plan


class ComparisonMath(unittest.TestCase):
    def test_swap_changes_sign_and_keeps_absolute(self):
        left, right = 200.0, 150.0
        self.assertAlmostEqual(absolute_difference(left, right), 50.0)
        self.assertAlmostEqual(absolute_difference(right, left), 50.0)
        self.assertAlmostEqual(signed_percent(left, right), -25.0)
        self.assertAlmostEqual(signed_percent(right, left), 100.0 * (left - right) / right)

    def test_zero_reference_keeps_difference_and_drops_percent(self):
        self.assertEqual(absolute_difference(0.0, 3.0), 3.0)
        self.assertIsNone(signed_percent(0.0, 3.0))
        self.assertEqual(percent_text(0.0, 3.0), "—")

    def test_missing_values_are_marked(self):
        self.assertEqual(display_number({"state": "missing", "value": None}), "missing")
        self.assertEqual(display_number({"state": "truncated", "value": 12.0}), "truncated")
        self.assertIsNone(absolute_difference(None, 1.0))
        self.assertEqual(percent_text(None, 1.0), "—")


class RowIsolation(unittest.TestCase):
    def test_edit_does_not_change_base_or_other_row(self):
        plan = _plan()
        first = PlanRow("a", "A", cell_size=0.01, max_level=4)
        second = PlanRow("b", "B", cell_size=0.02, max_level=2)
        plan.rows = [first, second]
        before = dict(plan.base_inputs)
        other = (second.cell_size, second.max_level)
        first.cell_size = 0.005
        note_settings_edit(plan, first)
        self.assertEqual(plan.base_inputs, before)
        self.assertEqual((second.cell_size, second.max_level), other)
        applied = apply_row_inputs(plan, first)
        self.assertEqual(plan.base_inputs["radius"], 0.2)
        self.assertEqual(applied["cell_size"], 0.005)
        self.assertNotEqual(id(applied), id(plan.base_inputs))

    def test_old_result_is_hidden_after_an_edit_and_restored_when_undone(self):
        plan = _plan()
        row = PlanRow("a", "A", cell_size=0.01, case_dir="unused", status=STATUS_COMPLETED)
        plan.rows = [row]
        row.result_fingerprint = mesh_fingerprint(plan, row)
        row.cell_size = 0.02
        note_settings_edit(plan, row)
        self.assertEqual(row.status, STATUS_STALE)
        self.assertFalse(result_is_current(plan, row))
        row.cell_size = 0.01
        note_settings_edit(plan, row)
        self.assertEqual(row.status, STATUS_COMPLETED)
        self.assertEqual(row.result_fingerprint, mesh_fingerprint(plan, row))

    def test_planned_min_cell_and_comparison_kind(self):
        fixed = PlanRow("f", "Fixed", mesh_mode=MESH_FIXED, cell_size=0.02)
        self.assertAlmostEqual(planned_min_cell_m(fixed), 0.02)
        amr = PlanRow("a", "AMR", mesh_mode=MESH_AMR, cell_size=0.016, max_level=4)
        self.assertAlmostEqual(planned_min_cell_m(amr), 0.001)
        plan = _plan()
        coarse = PlanRow("c", "Coarse", cell_size=0.02, max_level=3, refine_interval=3, status=STATUS_REUSED)
        fine = PlanRow("n", "Fine", cell_size=0.01, max_level=4, refine_interval=12, status=STATUS_REUSED)
        for row in (coarse, fine):
            row.result_fingerprint = mesh_fingerprint(plan, row)
            row.case_dir = tempfile.gettempdir()
        self.assertEqual(comparison_kind(plan, [coarse, fine]), "Sensitivity study")


class ReuseAndHistory(unittest.TestCase):
    def _write_case(self, root: str, *, adaptive: bool, cell: float, end: float, interval: int) -> str:
        os.makedirs(os.path.join(root, "constant"), exist_ok=True)
        os.makedirs(os.path.join(root, "system"), exist_ok=True)
        os.makedirs(os.path.join(root, "postProcessing", "validationGauges2d", "0"), exist_ok=True)
        nx = 4
        span = cell * nx
        with open(os.path.join(root, "system", "blockMeshDict"), "w", encoding="utf-8") as handle:
            handle.write(
                f"vertices (\n(0 0 0)\n({span} 0 0)\n);\nhex (0 1 2 3 0 4 5 3)\n({nx} 4 1)\n"
            )
        mesh = "dynamicFvMesh adaptiveFvMesh;\n" if adaptive else "dynamicFvMesh staticFvMesh;\n"
        if adaptive:
            mesh += (
                f"refineInterval {interval};\nmaxRefinement 4;\nnBufferLayers 2;\n"
                "lowerRefineLevel 0.1;\nunrefineLevel 0.1;\nmaxCells 200000000;\n"
            )
        with open(os.path.join(root, "constant", "dynamicMeshDict"), "w", encoding="utf-8") as handle:
            handle.write(mesh)
        with open(os.path.join(root, "system", "controlDict"), "w", encoding="utf-8") as handle:
            handle.write(f"endTime {end};\nprobeLocations\n(\n(0.2 0 0)\n(0 0.2 0)\n);\n")
        with open(os.path.join(root, "log.blastFoam"), "w", encoding="utf-8") as handle:
            handle.write("ClockTime = 4 s\nEnd\n")
        times = " ".join(f"{i * 1.0e-6:.8e}" for i in range(10))
        # Arrival after t=0, peak, then return to atmosphere. Impulse stays rising.
        pressures = " ".join(
            ["101325"] + ["180000"] * 4 + ["250000"] + ["140000"] * 2 + ["101325"] + ["101000"]
        )
        impulses = " ".join(["0"] * 10)
        lines = [
            "# Probe 0 (0.2 0 0)",
            "# Probe 1 (0 0.2 0)",
        ]
        for time_text, pressure, impulse in zip(times.split(), pressures.split(), impulses.split()):
            lines.append(f"{time_text} {pressure} {pressure}")
        # Rewrite as one sample per line with both probes.
        samples = []
        pressure_values = [101325, 180000, 220000, 250000, 160000, 120000, 101325, 101000, 100900, 100800]
        for index, time_value in enumerate(i * 1.0e-6 for i in range(10)):
            samples.append(f"{time_value:.8e} {pressure_values[index]} {pressure_values[index]}")
        text = "\n".join(lines[:2] + samples) + "\n"
        for field in ("p", "impulse"):
            with open(
                os.path.join(root, "postProcessing", "validationGauges2d", "0", field),
                "w",
                encoding="utf-8",
            ) as handle:
                handle.write(text if field == "p" else text.replace("250000", "1").replace("220000", "1"))
        return root

    def test_matching_case_is_reusable_and_a_different_interval_is_not(self):
        plan = _plan()
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, buffer_layers=2, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            self._write_case(root, adaptive=True, cell=0.01, end=4.0e-5, interval=3)
            self.assertTrue(case_supports_row(root, plan, row))
            row.refine_interval = 12
            self.assertFalse(case_supports_row(root, plan, row))

    def test_truncated_impulse_is_not_a_completed_value(self):
        plan = _plan()
        plan.end_time_s = 1.0e-4
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            self._write_case(root, adaptive=True, cell=0.01, end=4.0e-5, interval=3)
            row.case_dir = root
            row.status = STATUS_COMPLETED
            row.result_fingerprint = mesh_fingerprint(plan, row)
            # End time on the plan is later than the history, so the positive phase is incomplete.
            impulse = gauge_metric(plan, row, 0, METRIC_IMPULSE)
            self.assertEqual(impulse["state"], "truncated")
            self.assertIsNone(impulse["value"])
            self.assertEqual(display_number(impulse), "truncated")
            peak = gauge_metric(plan, row, 0, METRIC_PEAK)
            self.assertEqual(peak["value"], 250000.0 - 101325.0)


if __name__ == "__main__":
    unittest.main()
