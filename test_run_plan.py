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
    METRIC_PRESSURE,
    STATUS_COMPLETED,
    STATUS_REUSED,
    STATUS_STALE,
    PlanGauge,
    PlanRow,
    RunPlan,
    absolute_difference,
    apply_row_inputs,
    case_identity,
    case_supports_row,
    comparison_kind,
    display_number,
    gauge_distance,
    gauge_metric,
    match_gauge_index,
    _block_cell_size,
    _stage_of_case,
    metric_for_gauge,
    line_key,
    log_status,
    note_settings_edit,
    percent_text,
    planned_min_cell_m,
    result_column_headers,
    requested_record,
    result_is_current,
    sampling_line,
    signed_percent,
    expected_charge_selector,
    write_case_identity,
)


def _plan() -> RunPlan:
    return RunPlan(
        stage="2D",
        base_inputs={
            "mass_kg": 1.0,
            "rho_charge": 1630.0,
            "energy_j_per_kg": 4.29e6,
            "material_name": "TNT",
            "t_atm": 288.15,
            "radius": 0.2,
            "height": 0.2,
            "p_atm": 101325.0,
            "height_of_burst": 0.0,
            "charge_shape": "Sphere",
            "initialization_source": "Direct Charge",
            "bottom_boundary": "Reflecting slip wall",
            "outer_boundary": "Open",
            "top_boundary": "Open",
            "source_model": "JWL_DETONATION",
        },
        gauges=[PlanGauge("G1", 0.2, 0.0, 0.0), PlanGauge("G2", 0.0, 0.2, 0.0)],
        end_time_s=4.0e-5,
        p_atm=101325.0,
        source_center=(0.0, 0.0, 0.0),
    )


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
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, status=STATUS_COMPLETED)
        plan.rows = [row]
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row)
            row.case_dir = root
            row.result_fingerprint = case_identity(root)
            self.assertTrue(result_is_current(plan, row))
            row.cell_size = 0.02
            note_settings_edit(plan, row)
            self.assertEqual(row.status, STATUS_STALE)
            self.assertFalse(result_is_current(plan, row))
            other = PlanRow("b", "B", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, status=STATUS_REUSED)
            other.case_dir = root
            other.result_fingerprint = case_identity(root)
            plan.rows.append(other)
            self.assertTrue(result_is_current(plan, other))
            row.cell_size = 0.01
            note_settings_edit(plan, row)
            self.assertEqual(row.status, STATUS_COMPLETED)
            self.assertEqual(row.result_fingerprint, case_identity(root))
            self.assertEqual(other.status, STATUS_REUSED)
            self.assertEqual(other.result_fingerprint, case_identity(root))

    def test_planned_min_cell_and_comparison_kind(self):
        fixed = PlanRow("f", "Fixed", mesh_mode=MESH_FIXED, cell_size=0.02)
        self.assertAlmostEqual(planned_min_cell_m(fixed), 0.02)
        amr = PlanRow("a", "AMR", mesh_mode=MESH_AMR, cell_size=0.016, max_level=4)
        self.assertAlmostEqual(planned_min_cell_m(amr), 0.001)
        plan = _plan()
        coarse = PlanRow("c", "Coarse", cell_size=0.02, max_level=3, refine_interval=3, status=STATUS_REUSED)
        fine = PlanRow("n", "Fine", cell_size=0.01, max_level=4, refine_interval=12, status=STATUS_REUSED)
        plan.rows = [coarse, fine]
        with tempfile.TemporaryDirectory() as root:
            coarse_dir = os.path.join(root, "coarse")
            fine_dir = os.path.join(root, "fine")
            _write_case(coarse_dir, plan, coarse)
            _write_case(fine_dir, plan, fine)
            coarse.case_dir = coarse_dir
            fine.case_dir = fine_dir
            coarse.result_fingerprint = case_identity(coarse_dir)
            fine.result_fingerprint = case_identity(fine_dir)
            self.assertEqual(comparison_kind(plan, [coarse, fine]), "Sensitivity study")


def _write_case(root: str, plan: RunPlan, row: PlanRow, *, mass_kg: float = None, selector: str = None, source_time: str = None) -> str:
    os.makedirs(os.path.join(root, "constant"), exist_ok=True)
    os.makedirs(os.path.join(root, "system"), exist_ok=True)
    os.makedirs(os.path.join(root, "0.orig"), exist_ok=True)
    os.makedirs(os.path.join(root, "postProcessing", "validationGauges2d", "0"), exist_ok=True)
    cell = float(row.cell_size)
    nx = 4
    span = cell * nx
    with open(os.path.join(root, "system", "blockMeshDict"), "w", encoding="utf-8") as handle:
        handle.write(f"vertices (\n(0 0 0)\n({span} 0 0)\n);\nhex (0 1 2 3 0 4 5 3)\n({nx} 4 1)\n")
    if row.mesh_mode == MESH_AMR:
        mesh = (
            "dynamicFvMesh adaptiveFvMesh;\n"
            f"refineInterval {int(row.refine_interval)};\n"
            f"unrefineInterval {int(row.refine_interval)};\n"
            f"maxRefinement {int(row.max_level)};\n"
            f"nBufferLayers {int(row.buffer_layers)};\n"
            f"lowerRefineLevel {float(row.lower_threshold)};\n"
            f"unrefineLevel {float(row.unrefine_threshold)};\n"
            f"maxCells {int(row.max_cells)};\n"
        )
    else:
        mesh = "dynamicFvMesh staticFvMesh;\n"
    with open(os.path.join(root, "constant", "dynamicMeshDict"), "w", encoding="utf-8") as handle:
        handle.write(mesh)
    probes = "\n".join(f"({gauge.x} {gauge.y} {gauge.z})" for gauge in plan.gauges)
    with open(os.path.join(root, "system", "controlDict"), "w", encoding="utf-8") as handle:
        handle.write(f"endTime {plan.end_time_s};\npRef {plan.p_atm};\nprobeLocations\n(\n{probes}\n);\n")
    mass = plan.base_inputs["mass_kg"] if mass_kg is None else mass_kg
    rho = plan.base_inputs["rho_charge"]
    chosen = selector or "sphericalMassToCell"
    centre = plan.source_center or (0.0, 0.0, 0.0)
    with open(os.path.join(root, "system", "setFieldsDict"), "w", encoding="utf-8") as handle:
        handle.write(
            f"{chosen}\n{{\n    rho {rho};\n    mass {mass};\n"
            f"    centre ({centre[0]} {centre[1]} {centre[2]});\n}}\n"
        )
    with open(os.path.join(root, "ggui_jwl_energy.json"), "w", encoding="utf-8") as handle:
        handle.write(
            '{"material_name": "TNT", "user_inputs": {'
            f'"E_charge_J_kg": {plan.base_inputs["energy_j_per_kg"]}, '
            f'"rho0_kg_m3": {rho}, "W_kg": {mass}'
            "}}\n"
        )
    with open(os.path.join(root, "0.orig", "p"), "w", encoding="utf-8") as handle:
        handle.write(f"internalField uniform {plan.p_atm};\n")
    with open(os.path.join(root, "0.orig", "T"), "w", encoding="utf-8") as handle:
        handle.write(f"internalField uniform {plan.base_inputs['t_atm']};\n")
    with open(os.path.join(root, "0.orig", "U"), "w", encoding="utf-8") as handle:
        handle.write(
            "boundaryField\n{\n"
            "    ground { type slip; }\n"
            "    outerRadius { type zeroGradient; }\n"
            "    top { type zeroGradient; }\n"
            "}\n"
        )
    with open(os.path.join(root, "log.blastFoam"), "w", encoding="utf-8") as handle:
        handle.write("ClockTime = 4 s\nEnd\n")
    if source_time is not None:
        escaped = plan.source_case.replace("\\", "\\\\")
        with open(os.path.join(root, "mapping_report.json"), "w", encoding="utf-8") as handle:
            handle.write('{"source_case": "' + escaped + '", "source_time": "' + source_time + '"}\n')
    samples = ["# Probe 0 (0.2 0 0)", "# Probe 1 (0 0.2 0)"]
    pressure_values = [101325, 180000, 220000, 250000, 160000, 120000, 101325, 101000, 100900, 100800]
    for index in range(10):
        samples.append(f"{index * 1.0e-6:.8e} {pressure_values[index]} {pressure_values[index]}")
    text = "\n".join(samples) + "\n"
    for field in ("p", "impulse"):
        with open(os.path.join(root, "postProcessing", "validationGauges2d", "0", field), "w", encoding="utf-8") as handle:
            handle.write(text if field == "p" else text.replace("250000", "1").replace("220000", "1"))
    return root


class ReuseAndHistory(unittest.TestCase):
    def test_matching_case_is_reusable_and_a_different_interval_is_not(self):
        plan = _plan()
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, buffer_layers=2, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row)
            write_case_identity(root, plan, row)
            self.assertTrue(case_supports_row(root, plan, row))
            self.assertEqual(case_identity(root), write_case_identity(root, plan, row))
            row.refine_interval = 12
            self.assertFalse(case_supports_row(root, plan, row))

    def test_mass_change_rejects_an_otherwise_identical_case(self):
        plan = _plan()
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, buffer_layers=2, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row, mass_kg=2.0)
            self.assertFalse(case_supports_row(root, plan, row))
            identity = case_identity(root)
            self.assertTrue(identity)
            row.case_dir = root
            row.status = STATUS_COMPLETED
            row.result_fingerprint = identity
            self.assertFalse(result_is_current(plan, row))
            write_case_identity(root, plan, row)
            self.assertEqual(case_identity(root), "")

    def test_plan_fingerprint_cannot_identify_an_older_case(self):
        plan = _plan()
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, buffer_layers=2, refine_interval=3)
        plan.rows = [row]
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row)
            identity = case_identity(root)
            self.assertTrue(identity)
            row.case_dir = root
            row.status = STATUS_REUSED
            row.result_fingerprint = "not-the-case"
            self.assertFalse(result_is_current(plan, row))
            row.result_fingerprint = identity
            self.assertTrue(result_is_current(plan, row))
            reopened = RunPlan.from_dict(plan.to_dict())
            reopened.rows[0].case_dir = root
            reopened.rows[0].status = STATUS_REUSED
            reopened.rows[0].result_fingerprint = identity
            self.assertTrue(result_is_current(reopened, reopened.rows[0]))

    def test_unresolved_latest_and_wrong_resolved_time_are_rejected(self):
        plan = _plan()
        plan.mapped = True
        plan.source_case = "C:/source/case"
        plan.source_time = "latest"
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, buffer_layers=2, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row, source_time="latest")
            self.assertFalse(case_supports_row(root, plan, row))
            plan.source_time = "0.0002"
            _write_case(root, plan, row, source_time="0.0001")
            self.assertFalse(case_supports_row(root, plan, row))
            plan.source_time = "0.0001"
            self.assertTrue(case_supports_row(root, plan, row))

    def test_direct_charge_ignores_a_stale_mapping_path_and_extra_probes(self):
        plan = _plan()
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, buffer_layers=2, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row)
            with open(os.path.join(root, "case_2d.json"), "w", encoding="utf-8") as handle:
                handle.write(
                    '{"dimension": "2D-axisymmetric", "initialization_source": "Direct Charge", '
                    '"mapping": {"case_path": "C:/old/source", "specific_time": ""}}\n'
                )
            control = os.path.join(root, "system", "controlDict")
            with open(control, "a", encoding="utf-8") as handle:
                handle.write("\nprobeLocations\n(\n(0.2 0 0)\n(0 0.2 0)\n(0.4 0 0)\n);\n")
            self.assertTrue(case_supports_row(root, plan, row))

    def test_detonation_height_change_rejects_the_same_mesh(self):
        plan = _plan()
        plan.base_inputs["detonation_height"] = 0.0
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, buffer_layers=2, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row)
            os.makedirs(os.path.join(root, "constant"), exist_ok=True)
            with open(os.path.join(root, "constant", "phaseProperties"), "w", encoding="utf-8") as handle:
                handle.write("points ((0 0 0));\n")
            self.assertTrue(case_supports_row(root, plan, row))
            plan.base_inputs["detonation_height"] = 0.2
            self.assertFalse(case_supports_row(root, plan, row))

    def test_hemisphere_selector_is_not_a_sphere(self):
        plan = _plan()
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, buffer_layers=2, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row, selector="hemisphericalMassToCell")
            self.assertFalse(case_supports_row(root, plan, row))

    def test_truncated_impulse_is_not_a_completed_value(self):
        plan = _plan()
        plan.end_time_s = 1.0e-4
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row)
            row.case_dir = root
            row.status = STATUS_COMPLETED
            write_case_identity(root, plan, row)
            row.result_fingerprint = case_identity(root)
            impulse = gauge_metric(plan, row, 0, METRIC_IMPULSE)
            self.assertEqual(impulse["state"], "truncated")
            self.assertIsNone(impulse["value"])
            self.assertEqual(display_number(impulse), "truncated")
            peak = gauge_metric(plan, row, 0, METRIC_PEAK)
            self.assertEqual(peak["value"], 250000.0 - 101325.0)

    def test_terminate_arrival_counts_as_a_completed_log(self):
        from completion_1d import (
            STOP_REASON_WAVE_RADIUS_REACHED,
            CompletionRecord,
            save_wave_stop,
        )

        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "log.blastFoam"), "w", encoding="utf-8") as handle:
                handle.write("Time = 0.001\nCalculating Fluxes\n")
            self.assertEqual(log_status(root), "interrupted")
            save_wave_stop(
                root,
                CompletionRecord(
                    mode="terminate",
                    wave_radius_reached=True,
                    stop_reason=STOP_REASON_WAVE_RADIUS_REACHED,
                    detected_arrival_time_s=0.001,
                ),
                "2d",
            )
            self.assertEqual(log_status(root), "completed")
            with open(os.path.join(root, "log.blastFoam"), "a", encoding="utf-8") as handle:
                handle.write("--> FOAM FATAL ERROR:\n")
            self.assertEqual(log_status(root), "failed")

    def test_2d_terminate_identity_uses_the_written_sentinel_end(self):
        plan = RunPlan(
            stage="2D",
            end_time_s=4.0e-4,
            base_inputs={"stop_mode": "terminate"},
        )
        row = PlanRow("a", "A", mesh_mode=MESH_FIXED, cell_size=0.05)
        self.assertEqual(requested_record(plan, row)["end_time_s"], 1.0e15)
        plan.base_inputs["stop_mode"] = "end_time"
        self.assertAlmostEqual(requested_record(plan, row)["end_time_s"], 4.0e-4)

    def test_1d_wedge_is_recognized_and_its_snapped_cell_matches(self):
        from run_plan import _one_d_cell_agrees, _requested_boundaries, _velocity_type

        self.assertEqual(_velocity_type("Terminate"), "zeroGradient")
        plan = RunPlan(
            stage="1D",
            base_inputs={"stop_mode": "terminate", "right_boundary": "slip"},
        )
        self.assertEqual(_requested_boundaries(plan), {"outlet": "zeroGradient"})
        span = 0.365
        built = span / 20.0
        self.assertTrue(_one_d_cell_agrees(0.02, built, 20, span))
        self.assertFalse(_one_d_cell_agrees(0.01, built, 20, span))
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "system"))
            with open(os.path.join(root, "system", "blockMeshDict"), "w", encoding="utf-8") as handle:
                handle.write(
                    "vertices\n(\n"
                    + "(0.385 0 0)\n" * 4
                    + "(0.02 0 0)\n" * 4
                    + ");\nhex (0 3 2 1 4 7 6 5) (1 1 20) simpleGrading (1 1 1)\n"
                )
            self.assertEqual(_stage_of_case(root), "1D")
            self.assertAlmostEqual(_block_cell_size(root), 0.365 / 20.0, places=6)

    def test_1d_gauge_matches_the_cone_ray(self):
        gauge = PlanGauge("G1", 0.2, 0.0, 0.0)
        locations = ["0.197611 0.0308206 0", "0.100000 0.015000 0"]
        self.assertIsNone(match_gauge_index(locations, gauge))
        self.assertEqual(match_gauge_index(locations, gauge, radial=True), 0)

    def test_configured_gauge_is_found_when_validation_probes_differ(self):
        plan = _plan()
        plan.gauges = [PlanGauge("G1", 0.2, 0.0, 0.0)]
        row = PlanRow("a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, refine_interval=3)
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, plan, row)
            automatic = os.path.join(root, "postProcessing", "validationGauges2d", "0", "p")
            with open(automatic, "w", encoding="utf-8") as handle:
                handle.write("# Probe 0 (0.5 0 0)\n0.0 101325\n1e-5 101325\n")
            user = os.path.join(root, "postProcessing", "probes2d", "0")
            os.makedirs(user, exist_ok=True)
            with open(os.path.join(user, "p"), "w", encoding="utf-8") as handle:
                handle.write("# Probe 0 (0.2 0 0)\n0.0 101325\n1e-5 180000\n2e-5 101325\n")
            row.case_dir = root
            row.status = STATUS_COMPLETED
            write_case_identity(root, plan, row)
            row.result_fingerprint = case_identity(root)
            result = metric_for_gauge(plan, row, plan.gauges[0], METRIC_PRESSURE)
            self.assertEqual(result["state"], "series")
            self.assertEqual(result["series"][1][1], 180000.0 - 101325.0)

    def test_capture_uses_the_time_a_stopped_run_reached(self):
        from completion_1d import RUN_MODE_TERMINATE, CompletionRecord, write_2d_wave_stop
        from run_plan import reference_end_time_s

        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "0.001"))
            os.makedirs(os.path.join(root, "system"))
            with open(os.path.join(root, "system", "controlDict"), "w", encoding="utf-8") as handle:
                handle.write("endTime 1e+15;\n")
            write_2d_wave_stop(
                root,
                CompletionRecord(
                    mode=RUN_MODE_TERMINATE,
                    final_solver_time_s=0.001339,
                    stop_reason="user_stopped",
                ),
            )
            self.assertAlmostEqual(reference_end_time_s(root, 0.01), 0.001339)

    def test_capture_falls_back_when_no_run_time_exists(self):
        from run_plan import reference_end_time_s

        self.assertAlmostEqual(reference_end_time_s(None, 0.01), 0.01)
        self.assertAlmostEqual(reference_end_time_s("", 0.01), 0.01)
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "0"))
            self.assertAlmostEqual(reference_end_time_s(root, 0.01), 0.01)


class DistanceAndColumns(unittest.TestCase):
    def test_displaced_source_and_distinct_horizontal_directions(self):
        plan = RunPlan(
            stage="3D",
            source_center=(0.4, 0.2, 0.3),
            gauges=[
                PlanGauge("East1", 0.5, 0.2, 0.3),
                PlanGauge("East2", 0.7, 0.2, 0.3),
                PlanGauge("North", 0.4, 0.2, 0.4),
            ],
        )
        self.assertAlmostEqual(gauge_distance(plan, plan.gauges[0]), 0.1)
        self.assertAlmostEqual(gauge_distance(plan, plan.gauges[1]), 0.3)
        self.assertAlmostEqual(gauge_distance(plan, plan.gauges[2]), 0.1)
        self.assertEqual(line_key(plan, plan.gauges[0]), line_key(plan, plan.gauges[1]))
        self.assertNotEqual(line_key(plan, plan.gauges[0]), line_key(plan, plan.gauges[2]))
        self.assertEqual(
            sampling_line(plan, plan.gauges[0], plan.gauges),
            sampling_line(plan, plan.gauges[1], plan.gauges),
        )
        self.assertEqual(sampling_line(plan, plan.gauges[2], plan.gauges), "North")

    def test_one_dimensional_distance_stays_radial(self):
        plan = RunPlan(stage="1D", source_center=(0.0, 0.0, 0.0), gauges=[PlanGauge("G", 0.15, 0.0, 0.0)])
        self.assertAlmostEqual(gauge_distance(plan, plan.gauges[0]), 0.15)
        shifted = RunPlan(stage="1D", source_center=(0.05, 0.0, 0.0), gauges=[PlanGauge("G", 0.15, 0.0, 0.0)])
        self.assertAlmostEqual(gauge_distance(shifted, shifted.gauges[0]), 0.10)

    def test_two_dimensional_distance_uses_height_of_burst(self):
        plan = RunPlan(
            stage="2D",
            source_center=(0.0, 0.2, 0.0),
            gauges=[PlanGauge("Ground", 0.3, 0.0, 0.0), PlanGauge("Level", 0.3, 0.2, 0.0)],
        )
        self.assertAlmostEqual(gauge_distance(plan, plan.gauges[0]), (0.3 ** 2 + 0.2 ** 2) ** 0.5)
        self.assertAlmostEqual(gauge_distance(plan, plan.gauges[1]), 0.3)

    def test_percent_column_stays_last_when_tolerance_is_on(self):
        headers = result_column_headers(["Run A", "Run B", "Run C"], "Run A", "Run B", True)
        self.assertEqual(headers[3:6], ["Run A", "Run B", "Run C"])
        self.assertEqual(headers[-3], "|B − A|")
        self.assertEqual(headers[-2], "Tolerance")
        self.assertEqual(headers[-1], "Run B vs Run A (%)")

    def test_fixed_sphere_uses_the_selector_the_generator_writes(self):
        plan = RunPlan(stage="3D", base_inputs={"charge_shape": "Sphere", "initialization_source": "Direct Charge"})
        fixed = PlanRow("a", "Fixed", mesh_mode=MESH_FIXED, cell_size=0.005)
        adapted = PlanRow("b", "AMR", mesh_mode=MESH_AMR, cell_size=0.005, max_level=1)
        self.assertEqual(expected_charge_selector(plan, fixed), "sphereToCell")
        self.assertEqual(expected_charge_selector(plan, adapted), "sphericalMassToCell")


class RunPlanLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_opening_layout_keeps_controls_visible(self):
        from PyQt5.QtCore import Qt
        from PyQt5.QtWidgets import QSizePolicy, QSplitter, QTabWidget
        from tab_run_plan import TabRunPlan

        tab = TabRunPlan()
        tab.resize(1100, 760)
        tab.show()
        self.app.processEvents()
        self.app.processEvents()

        self.assertGreaterEqual(tab.stage.minimumWidth(), 64)
        self.assertGreaterEqual(tab.stage.minimumHeight(), 26)
        self.assertGreaterEqual(tab.stage.height(), 26)
        self.assertFalse(tab._more_box.isVisible())
        self.assertEqual(tab._more_toggle.text(), "▸ More AMR settings")
        self.assertFalse(tab._more_toggle.isChecked())
        tab._more_toggle.setChecked(True)
        self.app.processEvents()
        self.assertTrue(tab._more_box.isVisible())
        self.assertEqual(tab._more_toggle.text(), "▾ More AMR settings")
        self.assertTrue(tab.refine_threshold.isVisible())
        self.assertTrue(tab.unrefine_threshold.isVisible())
        self.assertTrue(tab.max_cells.isVisible())

        self.assertIsInstance(tab._runs_split, QSplitter)
        self.assertIsInstance(tab._analysis_split, QSplitter)
        self.assertEqual(tab._runs_split.orientation(), Qt.Vertical)
        self.assertEqual(tab._analysis_split.orientation(), Qt.Horizontal)
        self.assertGreaterEqual(tab._analysis_split.widget(0).minimumWidth(), 260)
        runs_sizes = tab._runs_split.sizes()
        analysis_sizes = tab._analysis_split.sizes()
        self.assertEqual(len(runs_sizes), 2)
        self.assertEqual(len(analysis_sizes), 2)
        self.assertGreater(runs_sizes[1], runs_sizes[0])
        self.assertGreaterEqual(analysis_sizes[0], 260)
        self.assertGreater(analysis_sizes[1], analysis_sizes[0])

        for widget in (tab.metric, tab.run_a, tab.run_b, tab.tolerance):
            self.assertGreaterEqual(widget.minimumHeight(), 26)
            self.assertGreaterEqual(widget.height(), 26)
            policy = widget.sizePolicy()
            self.assertEqual(policy.horizontalPolicy(), QSizePolicy.Expanding)
            self.assertEqual(policy.verticalPolicy(), QSizePolicy.Fixed)

        self.assertGreaterEqual(tab.gauges.minimumHeight(), 110)
        self.assertEqual(
            [tab.gauges.horizontalHeaderItem(col).text() for col in range(3)],
            ["Gauge", "Distance [m]", "Line"],
        )
        self.assertIsInstance(tab._analysis_tabs, QTabWidget)
        self.assertEqual(tab._analysis_tabs.tabText(0), "Plot")
        self.assertEqual(tab._analysis_tabs.tabText(1), "Results Table")
        self.assertEqual(tab._analysis_tabs.currentIndex(), 0)
        self.assertIs(tab._analysis_tabs.widget(1), tab.results)
        if tab.canvas is not None:
            self.assertGreaterEqual(tab.canvas.minimumHeight(), 220)
            canvas_policy = tab.canvas.sizePolicy()
            self.assertEqual(canvas_policy.horizontalPolicy(), QSizePolicy.Expanding)
            self.assertEqual(canvas_policy.verticalPolicy(), QSizePolicy.Expanding)
            self.assertTrue(tab.canvas.isVisible())
        self.assertTrue(tab.plot_note.isVisible())
        for name in (
            "stage",
            "base_label",
            "table",
            "refine_threshold",
            "unrefine_threshold",
            "max_cells",
            "gauges",
            "metric",
            "run_a",
            "run_b",
            "use_tolerance",
            "tolerance",
            "kind_label",
            "outcome",
            "figure",
            "canvas",
            "results",
        ):
            self.assertTrue(hasattr(tab, name))
        tab.close()

    def test_mesh_column_combobox_updates_the_row(self):
        from PyQt5.QtCore import Qt
        from PyQt5.QtWidgets import QComboBox
        from tab_run_plan import TabRunPlan

        tab = TabRunPlan()
        tab.add_resolution()
        self.app.processEvents()
        combo = tab.table.cellWidget(0, 2)
        self.assertIsInstance(combo, QComboBox)
        self.assertEqual([combo.itemText(i) for i in range(combo.count())], ["Fixed", "AMR"])
        self.assertEqual(combo.currentText(), "AMR")
        self.assertFalse(tab.table.item(0, 2).flags() & Qt.ItemIsEditable)
        self.assertTrue(tab.table.item(0, 4).flags() & Qt.ItemIsEditable)
        combo.setCurrentText("Fixed")
        self.app.processEvents()
        self.assertEqual(tab.plan.rows[0].mesh_mode, MESH_FIXED)
        self.assertFalse(tab.table.item(0, 4).flags() & Qt.ItemIsEditable)
        combo = tab.table.cellWidget(0, 2)
        self.assertEqual(combo.currentText(), "Fixed")
        tab.close()

    def test_editing_end_time_updates_the_plan_and_stales_rows(self):
        from tab_run_plan import TabRunPlan

        tab = TabRunPlan()
        tab.plan = _plan()
        row = PlanRow(
            "a", "A", mesh_mode=MESH_AMR, cell_size=0.01, max_level=4, buffer_layers=2, refine_interval=3
        )
        tab.plan.rows = [row]
        with tempfile.TemporaryDirectory() as root:
            _write_case(root, tab.plan, row)
            write_case_identity(root, tab.plan, row)
            row.case_dir = root
            row.status = STATUS_COMPLETED
            row.result_fingerprint = case_identity(root)
            self.assertTrue(case_supports_row(root, tab.plan, row))
            tab._refresh_base_label()
            self.assertAlmostEqual(tab.end_time.value(), 4.0e-5)
            tab.end_time.setValue(2.0e-4)
            self.app.processEvents()
            self.assertAlmostEqual(tab.plan.end_time_s, 2.0e-4)
            self.assertAlmostEqual(apply_row_inputs(tab.plan, row)["end_time_s"], 2.0e-4)
            self.assertEqual(row.status, STATUS_STALE)
        tab.close()


if __name__ == "__main__":
    unittest.main()
