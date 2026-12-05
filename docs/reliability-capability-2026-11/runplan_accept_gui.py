"""Functional acceptance check for Run Plan. Not Stage 2 engineering evidence.

The three result cases are small text fixtures with known peaks. One extra case
has the same mesh and a different charge mass, and must not be reused. A later
section runs a short 2D fixed mesh and a short AMR mesh through the plan, then
the ordinary 2D Initialise / exact END buttons.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QFileDialog, QHeaderView, QMessageBox, QPushButton, QSplitter

from main_new import BlastFoamApp
from project_io import read_project
from run_plan import (
    MESH_AMR,
    MESH_FIXED,
    PlanGauge,
    PlanRow,
    RunPlan,
    reusable_case,
    write_case_identity,
)

OUT = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(OUT, "runplan_accept_cases")
PROJECT = os.path.join(OUT, "runplan_accept.ggui.json")
EXECUTE = os.path.join(OUT, "runplan_accept_execute.ggui.json")
SHOT = os.path.join(OUT, "runplan_accept.png")
REPORT = os.path.join(OUT, "runplan_accept_gui.json")
CENTER = (0.4, 0.2, 0.3)
GAUGES = (
    ("East1", 0.5, 0.2, 0.3, 100000.0),
    ("East2", 0.7, 0.2, 0.3, 80000.0),
    ("North", 0.4, 0.2, 0.4, 60000.0),
    ("Up", 0.4, 0.5, 0.3, 50000.0),
)
PEAK_SCALE = {"Run A": 1.0, "Run B": 1.1, "Run C": 1.2}
DIALOGS = []


def _dialogs() -> None:
    def record(kind):
        def inner(*args, **kwargs):
            text = ""
            if len(args) >= 3:
                text = str(args[2])
            DIALOGS.append(f"{kind}: {text}")
            print(kind, text, flush=True)
            return QMessageBox.Ok

        return inner

    QMessageBox.critical = record("critical")
    QMessageBox.warning = record("warning")
    QMessageBox.information = record("information")


def _wait(app, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.05)


def _click(window, label: str) -> None:
    for button in window.tab_run_plan.findChildren(QPushButton):
        if button.text() == label:
            button.click()
            return
    raise RuntimeError(f"button not found: {label}")


def _table(window) -> dict:
    table = window.tab_run_plan.results
    headers = [table.horizontalHeaderItem(column).text() for column in range(table.columnCount())]
    rows = []
    for row in range(table.rowCount()):
        rows.append([table.item(row, column).text() if table.item(row, column) else "" for column in range(table.columnCount())])
    return {"headers": headers, "rows": rows}


def _statuses(window) -> list:
    plan = window.tab_run_plan.plan
    return [
        {"name": row.name, "status": row.status, "case": os.path.basename(row.case_dir), "fingerprint": row.result_fingerprint}
        for row in plan.rows
    ]


def _build_plan() -> RunPlan:
    gauges = [PlanGauge(name, x, y, z) for name, x, y, z, _peak in GAUGES]
    rows = [
        PlanRow("run-a", "Run A", mesh_mode=MESH_FIXED, cell_size=0.05),
        PlanRow("run-b", "Run B", mesh_mode=MESH_FIXED, cell_size=0.025),
        PlanRow("run-c", "Run C", mesh_mode=MESH_AMR, cell_size=0.05, max_level=1, buffer_layers=2, refine_interval=3),
        PlanRow("run-bad", "Different mass", mesh_mode=MESH_FIXED, cell_size=0.05),
    ]
    return RunPlan(
        stage="3D",
        base_label="Functional comparison — not Stage 2 evidence",
        base_inputs={
            "mass_kg": 1.0,
            "rho_charge": 1630.0,
            "energy_j_per_kg": 4.29e6,
            "material_name": "TNT",
            "t_atm": 288.15,
            "p_atm": 101325.0,
            "charge_shape": "Sphere",
            "initialization_source": "Direct Charge",
            "source_model": "JWL_DETONATION",
            "charge_center": list(CENTER),
            "boundaries": {
                "xmin": "Reflecting slip wall",
                "xmax": "Open",
                "ymin": "Reflecting slip wall",
                "ymax": "Reflecting slip wall",
                "zmin": "Reflecting slip wall",
                "zmax": "Reflecting slip wall",
            },
        },
        gauges=gauges,
        p_atm=101325.0,
        end_time_s=4.0e-5,
        source_center=CENTER,
        selected_row_ids=["run-a", "run-b", "run-c"],
        reference_a="run-a",
        reference_b="run-b",
        metric_key="peak_overpressure",
        tolerance_enabled=True,
        tolerance_percent=5.0,
        selected_gauge_indexes=[0, 1, 2, 3],
        rows=rows,
    )


def _write_case(root: str, plan: RunPlan, row: PlanRow, scale: float, mass_kg: float) -> None:
    os.makedirs(os.path.join(root, "constant"), exist_ok=True)
    os.makedirs(os.path.join(root, "system"), exist_ok=True)
    os.makedirs(os.path.join(root, "0.orig"), exist_ok=True)
    os.makedirs(os.path.join(root, "postProcessing", "probes3d", "0"), exist_ok=True)
    cell = float(row.cell_size)
    count = 4
    span = cell * count
    with open(os.path.join(root, "system", "blockMeshDict"), "w", encoding="utf-8") as handle:
        handle.write(
            "vertices (\n"
            "(0 0 0)\n"
            f"({span} 0 0)\n"
            ");\n"
            f"hex (0 1 2 3 4 5 6 7) ({count} {count} {count})\n"
        )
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
    probes = "\n".join(f"({x} {y} {z})" for _name, x, y, z, _peak in GAUGES)
    with open(os.path.join(root, "system", "controlDict"), "w", encoding="utf-8") as handle:
        handle.write(f"endTime {plan.end_time_s};\npRef {plan.p_atm};\nprobeLocations\n(\n{probes}\n);\n")
    with open(os.path.join(root, "system", "setFieldsDict"), "w", encoding="utf-8") as handle:
        handle.write(
            "sphericalMassToCell\n{\n"
            f"    rho {plan.base_inputs['rho_charge']};\n"
            f"    mass {mass_kg};\n"
            f"    centre ({CENTER[0]} {CENTER[1]} {CENTER[2]});\n"
            "}\n"
        )
    with open(os.path.join(root, "ggui_jwl_energy.json"), "w", encoding="utf-8") as handle:
        json.dump(
            {
                "material_name": "TNT",
                "user_inputs": {
                    "E_charge_J_kg": plan.base_inputs["energy_j_per_kg"],
                    "rho0_kg_m3": plan.base_inputs["rho_charge"],
                    "W_kg": mass_kg,
                },
                "note": "Functional fixture for Run Plan acceptance. Not a Stage 2 measurement.",
            },
            handle,
            indent=2,
        )
    with open(os.path.join(root, "0.orig", "p"), "w", encoding="utf-8") as handle:
        handle.write(f"internalField uniform {plan.p_atm};\n")
    with open(os.path.join(root, "0.orig", "T"), "w", encoding="utf-8") as handle:
        handle.write(f"internalField uniform {plan.base_inputs['t_atm']};\n")
    with open(os.path.join(root, "0.orig", "U"), "w", encoding="utf-8") as handle:
        handle.write(
            "boundaryField\n{\n"
            "    xmin { type slip; }\n"
            "    xmax { type zeroGradient; }\n"
            "    ymin { type slip; }\n"
            "    ymax { type slip; }\n"
            "    zmin { type slip; }\n"
            "    zmax { type slip; }\n"
            "}\n"
        )
    with open(os.path.join(root, "log.blastFoam"), "w", encoding="utf-8") as handle:
        handle.write("ClockTime = 1 s\nEnd\n")
    header = [f"# Probe {index} ({x} {y} {z})" for index, (_name, x, y, z, _peak) in enumerate(GAUGES)]
    samples = []
    for step, factor in ((0, 0.0), (1, 0.4), (2, 1.0), (3, 0.2), (4, 0.0)):
        values = []
        for _name, _x, _y, _z, peak in GAUGES:
            values.append(f"{plan.p_atm + peak * scale * factor:.8g}")
        samples.append(f"{step * 1.0e-5:.8e} " + " ".join(values))
    text = "\n".join(header + samples) + "\n"
    for field in ("p", "impulse"):
        with open(os.path.join(root, "postProcessing", "probes3d", "0", field), "w", encoding="utf-8") as handle:
            handle.write(text)
    with open(os.path.join(root, "FUNCTIONAL_FIXTURE.txt"), "w", encoding="utf-8") as handle:
        handle.write("Functional Run Plan fixture. These peaks are not Stage 2 engineering results.\n")


def _prepare_cases(plan: RunPlan) -> dict:
    os.makedirs(CASES, exist_ok=True)
    paths = {}
    for row, scale in (
        (plan.rows[0], PEAK_SCALE["Run A"]),
        (plan.rows[1], PEAK_SCALE["Run B"]),
        (plan.rows[2], PEAK_SCALE["Run C"]),
    ):
        root = os.path.join(CASES, row.row_id)
        _write_case(root, plan, row, scale, 1.0)
        write_case_identity(root, plan, row)
        row.case_dir = root
        paths[row.name] = root
    bad = plan.rows[3]
    bad_root = os.path.join(CASES, "different_mass")
    _write_case(bad_root, plan, bad, 1.0, 2.0)
    bad.case_dir = bad_root
    paths["Different mass"] = bad_root
    return paths


def _expected_distance(x: float, y: float, z: float) -> float:
    return math.dist((x, y, z), CENTER)


def _line_xs(window) -> list:
    figure = window.tab_run_plan.figure
    if figure is None or not figure.axes:
        return []
    found = []
    for line in figure.axes[0].lines:
        found.append(
            {
                "label": line.get_label(),
                "x": [float(value) for value in line.get_xdata()],
                "y": [float(value) for value in line.get_ydata()],
                "style": line.get_linestyle(),
            }
        )
    return found


def _comparison(app) -> dict:
    plan = _build_plan()
    paths = _prepare_cases(plan)
    rejected = reusable_case(plan, plan.rows[0], [paths["Different mass"]])
    window = BlastFoamApp()
    window.show()
    window.resize(1680, 980)
    window.tab_run_plan.load_state(plan.to_dict())
    window.tabs.setCurrentWidget(window.tab_run_plan)
    _wait(app, 0.4)
    _click(window, "Run selected")
    deadline = time.time() + 30
    while time.time() < deadline:
        app.processEvents()
        statuses = [row.status for row in window.tab_run_plan.plan.rows[:3]]
        if statuses == ["reused", "reused", "reused"]:
            break
        time.sleep(0.1)
    _wait(app, 0.6)
    table = _table(window)
    east1 = table["rows"][0]
    expected_percent = 100.0 * (110000.0 - 100000.0) / 100000.0
    report = {
        "fixture_note": "Functional fixtures, not Stage 2 engineering evidence.",
        "cases": paths,
        "incompatible_mass_kg": 2.0,
        "incompatible_rejected": rejected == "",
        "statuses_after_run": _statuses(window),
        "table_before_swap": table,
        "expected_east1_distance_m": _expected_distance(0.5, 0.2, 0.3),
        "expected_north_distance_m": _expected_distance(0.4, 0.2, 0.4),
        "expected_east2_distance_m": _expected_distance(0.7, 0.2, 0.3),
        "expected_percent_b_vs_a": expected_percent,
        "displayed_east1_percent": east1[-1] if east1 else "",
        "displayed_east1_difference": east1[-3] if len(east1) >= 3 else "",
        "plot_lines": _line_xs(window),
    }
    tab = window.tab_run_plan
    names = [tab.run_a.itemText(index) for index in range(tab.run_a.count())]
    tab.run_a.setCurrentText("Run B")
    tab.run_b.setCurrentText("Run A")
    _wait(app, 0.4)
    swapped = _table(window)
    report["table_after_swap"] = swapped
    report["columns_after_swap"] = swapped["headers"]
    report["third_run_still_present"] = "Run C" in swapped["headers"]
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (PROJECT, "GGUI Project (*.ggui.json)")
    window._on_save_model_as()
    _wait(app, 0.5)
    window.close()
    _wait(app, 0.3)
    reopened = BlastFoamApp()
    reopened.show()
    reopened.resize(1680, 980)
    QFileDialog.getOpenFileName = lambda *args, **kwargs: (PROJECT, "GGUI Project (*.ggui.json)")
    reopened._on_open_model()
    _wait(app, 0.8)
    reopened.tabs.setCurrentWidget(reopened.tab_run_plan)
    reopened.resize(1920, 1080)
    plan_tab = reopened.tab_run_plan
    header = plan_tab.results.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
    plan_tab.results.resizeColumnsToContents()
    for splitter in plan_tab.findChildren(QSplitter):
        splitter.setSizes([120, 360, 280])
    _wait(app, 0.5)
    report["reopened_table"] = _table(reopened)
    report["reopened_reference"] = [
        reopened.tab_run_plan.run_a.currentText(),
        reopened.tab_run_plan.run_b.currentText(),
    ]
    report["reopened_tolerance"] = reopened.tab_run_plan.use_tolerance.isChecked()
    report["reopened_statuses"] = _statuses(reopened)
    report["reopened_selected"] = list(reopened.tab_run_plan.plan.selected_row_ids)
    pixmap = reopened.grab()
    report["screenshot_saved"] = bool(pixmap.save(SHOT))
    report["screenshot"] = SHOT
    reopened.close()
    _wait(app, 0.2)
    return report


def _snapshot_2d(window) -> dict:
    inputs = window.tab_2d.get_case_inputs()
    return {
        "radius": inputs.radius,
        "height": inputs.height,
        "cell": inputs.cell_size,
        "mass": inputs.mass_kg,
        "end": inputs.end_time_s,
        "mesh": inputs.mesh_mode,
        "probes": [(probe.name, probe.radius, probe.height) for probe in inputs.probes],
    }


def _wait_status(app, window, contains: str, seconds: float) -> str:
    deadline = time.time() + seconds
    last = ""
    while time.time() < deadline:
        app.processEvents()
        last = window.status_bar.lbl_status.text()
        lowered = last.lower()
        if contains.lower() in lowered or lowered.startswith("done") or "fail" in lowered or "validation" in lowered:
            return last
        time.sleep(0.1)
    return last


def _execution(app) -> dict:
    window = BlastFoamApp()
    window.show()
    window.resize(1400, 900)
    tab = window.tab_2d
    window.tabs.setCurrentWidget(tab)
    tab.spin_radius.setValue(0.2)
    tab.spin_height.setValue(0.2)
    tab.spin_cell.setValue(0.008)
    tab.spin_mass.setValue(0.2)
    tab.spin_hob.setValue(0.0)
    tab.spin_det_height.setValue(0.0)
    tab.spin_end_time.setValue(5.0e-6)
    tab.rad_fixed_mesh.setChecked(True)
    tab.btn_add_probe.click()
    probe = tab.tbl_probes
    probe.item(0, 1).setText("0.1")
    probe.item(0, 2).setText("0")
    before = _snapshot_2d(window)
    empty_plan = window.tab_run_plan.plan.to_dict()
    tab.btn_initialize.click()
    init_status = _wait_status(app, window, "Initialized", 180)
    case_dir = getattr(window, "active_case_dir_2d", None)
    tab.btn_exact_end.click()
    run_status = _wait_status(app, window, "complete", 180)
    if "complete" not in run_status.lower() and "end" not in run_status.lower():
        run_status = _wait_status(app, window, "End", 30)
    after_single = _snapshot_2d(window)
    report = {
        "single_run_before": before,
        "single_run_after": after_single,
        "single_run_inputs_unchanged": before == after_single,
        "single_run_case": case_dir,
        "single_run_init_status": init_status,
        "single_run_status": run_status,
        "plan_unchanged_by_single_run": window.tab_run_plan.plan.to_dict() == empty_plan,
        "dialogs": list(DIALOGS),
    }
    window.tabs.setCurrentWidget(window.tab_run_plan)
    _click(window, "Use current stage setup")
    _wait(app, 0.2)
    _click(window, "Add resolution")
    _click(window, "Add resolution")
    _wait(app, 0.2)
    plan_tab = window.tab_run_plan
    plan_tab.table.item(0, 2).setText("Fixed")
    plan_tab.table.item(1, 4).setText("1")
    _wait(app, 0.2)
    base_after_rows = _snapshot_2d(window)
    plan_tab.table.item(0, 0).setCheckState(Qt.Checked)
    plan_tab.table.item(1, 0).setCheckState(Qt.Checked)
    _click(window, "Run selected")
    deadline = time.time() + 240
    while time.time() < deadline:
        app.processEvents()
        statuses = [row.status for row in plan_tab.plan.rows]
        if len(statuses) == 2 and all(status in ("completed", "reused", "failed", "interrupted") for status in statuses):
            break
        time.sleep(0.2)
    first_pass = _statuses(window)
    _click(window, "Run selected")
    deadline = time.time() + 60
    while time.time() < deadline:
        app.processEvents()
        statuses = [row.status for row in plan_tab.plan.rows]
        if statuses and all(status in ("reused", "completed", "failed", "interrupted") for status in statuses):
            if any(status == "reused" for status in statuses):
                break
        time.sleep(0.2)
    report["plan_rows_first_pass"] = first_pass
    report["plan_rows_second_pass"] = _statuses(window)
    report["base_after_plan"] = _snapshot_2d(window)
    report["base_preserved"] = base_after_rows == report["base_after_plan"]
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (EXECUTE, "GGUI Project (*.ggui.json)")
    window._on_save_model_as()
    _wait(app, 0.4)
    window.close()
    report["dialogs"] = list(DIALOGS)
    return report


def _plan_only(app) -> dict:
    window = BlastFoamApp()
    window.show()
    window.resize(1400, 900)
    tab = window.tab_2d
    window.tabs.setCurrentWidget(tab)
    tab.spin_radius.setValue(0.2)
    tab.spin_height.setValue(0.2)
    tab.spin_cell.setValue(0.008)
    tab.spin_mass.setValue(0.2)
    tab.spin_hob.setValue(0.0)
    tab.spin_det_height.setValue(0.0)
    tab.spin_end_time.setValue(5.0e-6)
    tab.rad_fixed_mesh.setChecked(True)
    if tab.tbl_probes.rowCount() == 0:
        tab.btn_add_probe.click()
    tab.tbl_probes.item(0, 1).setText("0.1")
    tab.tbl_probes.item(0, 2).setText("0")
    before = _snapshot_2d(window)
    window.tabs.setCurrentWidget(window.tab_run_plan)
    _click(window, "Use current stage setup")
    _wait(app, 0.2)
    _click(window, "Add resolution")
    _click(window, "Add resolution")
    plan_tab = window.tab_run_plan
    plan_tab.table.item(0, 2).setText("Fixed")
    plan_tab.table.item(1, 4).setText("1")
    _wait(app, 0.2)
    after_rows = _snapshot_2d(window)
    plan_tab.table.item(0, 0).setCheckState(Qt.Checked)
    plan_tab.table.item(1, 0).setCheckState(Qt.Checked)
    _click(window, "Run selected")
    deadline = time.time() + 240
    while time.time() < deadline:
        app.processEvents()
        rows = plan_tab.plan.rows
        if len(rows) == 2 and all(row.status in ("completed", "failed", "interrupted") and row.result_fingerprint for row in rows):
            break
        if len(rows) == 2 and all(row.status in ("failed", "interrupted") for row in rows):
            break
        time.sleep(0.2)
    first_pass = _statuses(window)
    _click(window, "Run selected")
    deadline = time.time() + 90
    while time.time() < deadline:
        app.processEvents()
        rows = plan_tab.plan.rows
        if len(rows) == 2 and all(row.status == "reused" for row in rows):
            break
        if len(rows) == 2 and all(row.status in ("failed", "interrupted") for row in rows):
            break
        time.sleep(0.2)
    report = {
        "base_before": before,
        "base_after_plan": _snapshot_2d(window),
        "base_preserved": after_rows == _snapshot_2d(window),
        "plan_rows_first_pass": first_pass,
        "plan_rows_second_pass": _statuses(window),
        "dialogs": list(DIALOGS),
    }
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (EXECUTE, "GGUI Project (*.ggui.json)")
    window._on_save_model_as()
    _wait(app, 0.4)
    window.close()
    return report


def _recapture(app) -> None:
    window = BlastFoamApp()
    window.show()
    window.resize(1920, 1080)
    QFileDialog.getOpenFileName = lambda *args, **kwargs: (PROJECT, "GGUI Project (*.ggui.json)")
    window._on_open_model()
    _wait(app, 0.6)
    window.tabs.setCurrentWidget(window.tab_run_plan)
    plan = window.tab_run_plan
    plan.table.setMaximumHeight(78)
    plan.canvas.setMinimumHeight(260)
    plan.results.setMinimumHeight(150)
    plan.run_a.setCurrentText("Run A")
    plan.run_b.setCurrentText("Run B")
    header = plan.results.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
    for splitter in plan.findChildren(QSplitter):
        if splitter.orientation() == Qt.Vertical and splitter.count() == 3:
            splitter.setSizes([140, 300, 180])
    _wait(app, 0.4)
    initial = _table(window)
    plan.run_a.setCurrentText("Run B")
    plan.run_b.setCurrentText("Run A")
    _wait(app, 0.3)
    swapped = _table(window)
    window.grab().save(SHOT)
    window.close()
    with open(REPORT, encoding="utf-8") as handle:
        report = json.load(handle)
    report["comparison"]["table_before_swap"] = initial
    report["comparison"]["reopened_table"] = swapped
    report["comparison"]["screenshot"] = SHOT
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)


def main() -> int:
    _dialogs()
    app = QApplication.instance() or QApplication([])
    if len(sys.argv) > 1 and sys.argv[1] == "plan":
        existing = {}
        if os.path.isfile(REPORT):
            with open(REPORT, encoding="utf-8") as handle:
                existing = json.load(handle)
        existing["plan_rerun"] = _plan_only(app)
        with open(REPORT, "w", encoding="utf-8") as handle:
            json.dump(existing, handle, indent=2)
        print("PLAN_DONE", flush=True)
        return 0
    if len(sys.argv) > 1 and sys.argv[1] == "recapture":
        _recapture(app)
        print("RECAPTURE_DONE", flush=True)
        return 0
    report = {"comparison": _comparison(app)}
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    try:
        report["execution"] = _execution(app)
    except Exception as exc:
        report["execution_error"] = repr(exc)
        report["dialogs"] = list(DIALOGS)
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print("ACCEPT_DONE", REPORT, flush=True)
    saved = read_project(PROJECT)
    print("PROJECT_HAS_PLAN", "run_plan" in saved.get("gui_state", {}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
