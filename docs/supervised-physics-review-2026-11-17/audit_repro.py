"""Isolated reproductions for the supervised physics audit.

Does not modify production modules. Writes a small JSON summary beside this file.
Heavy case trees stay in the process temp directory and are deleted.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

OUT = Path(__file__).resolve().parent / "audit_evidence.json"


def item_execution_plan():
    import inspect
    from execution_plan import ExecutionIntent, build_execution_plan

    signature = inspect.signature(build_execution_plan)
    with tempfile.TemporaryDirectory(prefix="ggui-audit-plan-") as case:
        os.makedirs(os.path.join(case, "system"), exist_ok=True)
        Path(case, "system", "controlDict").write_text(
            "FoamFile { version 2.0; }\nstartTime 0;\nendTime 1;\ndeltaT 1e-6;\n",
            encoding="utf-8",
        )
        plan = build_execution_plan(
            case, 1, ExecutionIntent.FRESH_FULL_PIPELINE, verify_restart=True
        )
    return {
        "has_verify_restart": "verify_restart" in signature.parameters,
        "fresh_command": plan.command,
        "status": "signature_accepts_keyword",
    }


def item_completion_and_amr():
    from validation.numerical import build_report, parse_solver_log

    log = "\n".join(
        [
            "Time = 1",
            "ExecutionTime = 0.2 s  ClockTime = 0.3 s",
            "Time = 3",
            "Refined from 10 to 20 cells",
            "Time = 4",
            "Unrefined from 20 to 12 cells",
            "ExecutionTime = 0.4 s  ClockTime = 0.5 s",
        ]
    )
    parsed = parse_solver_log(log)
    with tempfile.TemporaryDirectory(prefix="ggui-audit-owner-") as case:
        mesh = Path(case, "constant", "polyMesh")
        mesh.mkdir(parents=True)
        # One cell, six faces. The owner list length is the face count.
        (mesh / "owner").write_text("\n6\n(\n0\n0\n0\n0\n0\n0\n)\n", encoding="utf-8")
        Path(case, "log.blastFoam").write_text("Time = 1\n", encoding="utf-8")
        report = build_report(case, dim="3d")
    return {
        "completed_without_end_marker": parsed["completed"],
        "cells_series": parsed["cells_series"],
        "unrefine_events": parsed["unrefine_events"],
        "owner_fallback_n_cells": report.n_cells,
        "owner_fallback_series": list(zip(report.cells.time, report.cells.values)),
    }


def item_history_impulse():
    from validation.history_quality import assess_history

    times = list(range(11))
    pressure = [101325.0] * 11
    for i, value in enumerate((0, 0, 2e5, 4e5, 3e5, 2e5, 1e5, 5e4, 0, -1e3, -1e3)):
        pressure[i] = 101325.0 + value
    impulse = [float(i) for i in range(11)]
    intact = assess_history(times, pressure, impulse, p_atm=101325.0, reached_end=True)
    broken_pressure = list(pressure)
    broken_pressure[4] = float("nan")
    shifted = assess_history(times, broken_pressure, impulse, p_atm=101325.0, reached_end=True)
    return {
        "intact_end_time": intact.positive_phase_end_time_s,
        "intact_impulse": intact.impulse_pa_s,
        "intact_comparable": intact.comparable,
        "nan_end_time": shifted.positive_phase_end_time_s,
        "nan_impulse": shifted.impulse_pa_s,
        "nan_comparable": shifted.comparable,
    }


def item_conservation_factor():
    """Full-sphere azimuthal sector, not a hemisphere.

    For wedge angle ``theta`` and unit radius, the sector volume is ``2*theta/3``.
    ``theta/3`` is the same azimuthal slice of a hemisphere and is not passed in.
    The 1D spherical quadrature on two samples is reported separately and is not
    the denominator of the geometry ratio.
    """
    from validation.remap import WEDGE_HALF_ANGLE_DEG, conservation_1d_2d

    theta = 2.0 * math.radians(WEDGE_HALF_ANGLE_DEG)
    full_sphere_mass = 4.0 * math.pi / 3.0
    full_sphere_sector = 2.0 * theta / 3.0
    hemisphere_sector = theta / 3.0
    rows = conservation_1d_2d(
        r_1d=[0.0, 1.0],
        rho_1d=[1.0, 1.0],
        alpha_1d=None,
        r_2d=[0.5],
        z_2d=[0.0],
        rho_2d=[1.0],
        alpha_2d=None,
        cell_volume_2d=[full_sphere_sector],
        r_max=1.0,
    )
    row = rows[0]
    callers = []
    for path in ROOT.rglob("*.py"):
        if "supervised-physics-review" in path.parts or path.name == "audit_repro.py":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "conservation_1d_2d" in text:
            callers.append(str(path.relative_to(ROOT)))
    target = row.target
    return {
        "half_angle_deg": WEDGE_HALF_ANGLE_DEG,
        "theta_rad": theta,
        "volume_passed_m3": full_sphere_sector,
        "hemisphere_sector_not_used_m3": hemisphere_sector,
        "analytic_full_sphere_mass": full_sphere_mass,
        "function_source_two_point_quadrature": row.source,
        "function_target": target,
        "target_over_analytic_full_sphere": None if target is None else target / full_sphere_mass,
        "implied_scale_target_over_sector": None if target is None else target / full_sphere_sector,
        "revolution_scale_for_full_sphere": (2.0 * math.pi / theta),
        "geometry_string": row.geometry,
        "callers": callers,
    }


def item_energy_and_atmosphere():
    from bm3_reactant_energy import reactant_esref, stored_reactant_energy
    from generator_1d import Generator1D
    from generator_2d import Generator2D
    from models import CaseInputs1D
    from models_2d import CaseInputs2D

    rho0 = 1630.0
    temperature = 288.0
    omitted_esref = 1400.0 * 298.15  # blastFoam default Esref = Cv*Tref when omitted
    corrected = reactant_esref(rho0)
    with tempfile.TemporaryDirectory(prefix="ggui-audit-thermo-") as root:
        one = Path(root, "1d")
        two = Path(root, "2d")
        (one / "constant").mkdir(parents=True)
        (two / "constant").mkdir(parents=True)
        inputs_1d = CaseInputs1D(
            radius=1.1,
            cell_size=0.07,
            p_atm=80000.0,
            t_atm=300.0,
            mass_kg=1.0,
            rho_charge=rho0,
            energy_j_per_kg=4.29e6,
            material_props={"A": 1, "B": 1, "R1": 4, "R2": 1, "omega": 0.3, "rho": rho0},
            max_cfl=0.2,
            end_time_s=1e-3,
            material_name="TNT",
        )
        gen1 = Generator1D(str(one))
        gen1.write_constant_files(str(one), inputs_1d.material_props, inputs_1d.energy_j_per_kg, 0.05, (0.01, 0, 0), 0.01, rho0, "TNT")
        gen1.write_initial_conditions(str(one), inputs_1d)
        phase_1d = (one / "constant" / "phaseProperties").read_text(encoding="utf-8")
        rho_air = (one / "0.orig" / "rho.air").read_text(encoding="utf-8")
        gen2 = Generator2D(str(two))
        gen2._write_phase_properties(
            str(two),
            CaseInputs2D(
                initialization_source="Direct Charge",
                material_name="TNT",
                rho_charge=rho0,
                energy_j_per_kg=4.29e6,
                p_atm=80000.0,
                t_atm=300.0,
            ),
        )
        phase_2d = (two / "constant" / "phaseProperties").read_text(encoding="utf-8")
    from atmosphere import ambient_state

    amb = ambient_state(80000.0, 300.0)
    return {
        "rho0": rho0,
        "T_K": temperature,
        "stored_energy_omitted_Esref_j_per_kg": stored_reactant_energy(rho0, temperature, omitted_esref, rho0=rho0),
        "stored_energy_corrected_Esref_j_per_kg": stored_reactant_energy(rho0, temperature, corrected, rho0=rho0),
        "phase_1d_has_Esref": "Esref" in phase_1d,
        "phase_2d_has_Esref": "Esref" in phase_2d,
        "phase_2d_esref_line": next(line.strip() for line in phase_2d.splitlines() if "Esref" in line),
        "rho_air_written": next(line.strip() for line in rho_air.splitlines() if "internalField" in line),
        "ambient_rho_at_80kPa_300K": amb.rho,
    }


def _parse_block_mesh(text: str) -> dict:
    import re

    hex_match = re.search(r"hex\s*\([^)]*\)\s*\(\s*(\d+)\s+(\d+)\s+(\d+)\s*\)", text)
    if hex_match is None:
        raise RuntimeError("blockMeshDict has no hex division counts")
    vert_match = re.search(r"vertices\s*\((.*?)\)\s*;", text, flags=re.S)
    if vert_match is None:
        raise RuntimeError("blockMeshDict has no vertices block")
    coords = [
        tuple(float(part) for part in point)
        for point in re.findall(
            r"\(\s*([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s*\)",
            vert_match.group(1),
        )
    ]
    if len(coords) < 8:
        raise RuntimeError(f"blockMeshDict has {len(coords)} vertices, expected 8")
    radii = [math.sqrt(x * x + y * y + z * z) for x, y, z in coords[:8]]
    grading = re.search(r"simpleGrading\s*\(\s*([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s*\)", text)
    n_r = int(hex_match.group(3))
    # Vertices 0 and 7 are the outer and inner ends of one radial edge.
    edge = math.dist(coords[0], coords[7])
    return {
        "divisions": [int(hex_match.group(i)) for i in (1, 2, 3)],
        "n_radial": n_r,
        "r_min_m": min(radii),
        "r_max_m": max(radii),
        "radial_edge_m": edge,
        "radial_spacing_m": edge / n_r,
        "simple_grading": None if grading is None else [float(grading.group(i)) for i in (1, 2, 3)],
    }


def _generate_ig_case(root: str, name: str, inputs):
    from generator_1d import Generator1D
    from profiles import compute_recommended_1d, get_profile

    generator = Generator1D(root)
    charge_radius = generator.calculate_charge_radius(inputs.mass_kg, inputs.rho_charge)
    recommended = compute_recommended_1d(
        radius=inputs.radius,
        cell_size=inputs.cell_size,
        charge_radius=charge_radius,
        profile=get_profile("Balanced"),
        max_cfl_from_ui=inputs.max_cfl,
    )
    case_dir = Path(generator.generate(name, inputs, recommended))
    mesh = _parse_block_mesh((case_dir / "system" / "blockMeshDict").read_text(encoding="utf-8"))
    audit = json.loads((case_dir / "ggui_ig_source_audit.json").read_text(encoding="utf-8"))
    region = audit["source_region"]
    return {
        "requested_cell_size_m": inputs.cell_size,
        "requested_radius_m": inputs.radius,
        "requested_mass_kg": inputs.mass_kg,
        "charge_radius_m": charge_radius,
        "mesh_divisions": mesh["divisions"],
        "mesh_r_min_m": mesh["r_min_m"],
        "mesh_r_max_m": mesh["r_max_m"],
        "mesh_simple_grading": mesh["simple_grading"],
        "mesh_radial_edge_m": mesh["radial_edge_m"],
        "mesh_radial_spacing_m": mesh["radial_spacing_m"],
        "ig_audit_cell_size_m": region["cell_size_m"],
        "ig_audit_r_min_m": region["r_min_m"],
        "ig_audit_n_source_cells": region["n_source_cells"],
        "spacing_ratio_audit_over_mesh": region["cell_size_m"] / mesh["radial_spacing_m"],
        "audit_mass_error_rel": audit["conservation"]["mass_error_rel"],
        "audit_mass_basis": audit["conservation"]["basis"],
    }


def item_ig_spacing():
    from models import SOURCE_MODEL_IG, CaseInputs1D

    def make(mass_kg, cell_size, radius):
        return CaseInputs1D(
            radius=radius,
            cell_size=cell_size,
            p_atm=101325.0,
            t_atm=288.15,
            mass_kg=mass_kg,
            rho_charge=1600.0,
            energy_j_per_kg=4.0e6,
            material_props={},
            max_cfl=0.2,
            end_time_s=1e-4,
            source_model=SOURCE_MODEL_IG,
        )

    with tempfile.TemporaryDirectory(prefix="ggui-audit-ig-") as root:
        rejected = None
        try:
            _generate_ig_case(root, "rejected_1kg", make(1.0, 0.07, 1.1))
        except Exception as exc:
            rejected = f"{type(exc).__name__}: {exc}"
        generated = _generate_ig_case(root, "generated", make(8.0, 0.02, 1.1))
    return {
        "one_kg_cell_0p07_rejected_before_mesh": rejected,
        "generated_case": generated,
    }


def item_remap_package():
    """Import the copied remap bundle without the repository on sys.path.

    ``python -I`` enables ``-P``, so cwd and the script directory are absent
    until the probe inserts the case directory. The standard library stays.
    The process cwd is an empty directory, neither the repository nor the case.
    """
    from generator_3d import Generator3D

    probe_source = r"""
import json
import sys
from pathlib import Path

case = Path(__file__).resolve().parent
repo = Path(sys.argv[1]).resolve()
# python -I/-P omits cwd and the script directory, but it still provides the
# standard library. Keep that. Insert only the case directory ahead of it,
# and drop the repository if it appears.
def _under_repo(entry):
    if not entry:
        return True
    try:
        resolved = Path(entry).resolve()
    except OSError:
        return False
    return resolved == repo or repo in resolved.parents
sys.path = [str(case)] + [entry for entry in sys.path if not _under_repo(entry)]
modules = [
    "remap_radial",
    "remap_native_io",
    "remap_fields_2d",
    "remap_snapshot_1d",
    "remap_handoff_1d",
    "remap_extent",
    "completion_1d",
    "models",
    "validation.map_1d",
    "validation.metrics",
    "validation.probes",
]
loaded = {}
for name in modules:
    module = __import__(name, fromlist=["*"])
    loaded[name] = str(Path(module.__file__).resolve())
outside = [name for name, path in loaded.items() if case not in Path(path).parents and Path(path).parent != case]
try:
    import generator_3d
except ModuleNotFoundError:
    repo_module_visible = False
else:
    repo_module_visible = True
print(json.dumps({
    "loaded": loaded,
    "loaded_outside_case": outside,
    "repository_module_visible": repo_module_visible,
}))
"""
    with tempfile.TemporaryDirectory(prefix="ggui-audit-remap-") as case:
        Generator3D(case)._write_remap_radial_script(case, "/tmp/source", "5", (0.0, 0.0, 0.0))
        probe = Path(case) / "_audit_import_probe.py"
        probe.write_text(probe_source, encoding="utf-8")
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env["PYTHONNOUSERSITE"] = "1"
        with tempfile.TemporaryDirectory(prefix="ggui-audit-cwd-") as empty:
            completed = subprocess.run(
                [sys.executable, "-I", str(probe), str(ROOT)],
                cwd=empty,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
        names = sorted(path.name for path in Path(case).iterdir())
    parsed = None
    if completed.returncode == 0 and completed.stdout.strip():
        parsed = json.loads(completed.stdout)
    return {
        "returncode": completed.returncode,
        "probe": parsed,
        "stderr": completed.stderr.strip()[-800:],
        "copied_names": names,
        "launch_cwd_is_case": False,
        "python_flags": "-I",
    }


def item_custom_material_ui():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication
    from models import SOURCE_MODEL_IG, CaseInputs1D
    from project_io import build_project
    from tab_1d import Tab1D

    app = QApplication.instance() or QApplication([])
    tab = Tab1D()
    custom = {
        "rho": 1500.0,
        "A": 123456789.0,
        "B": 23456789.0,
        "R1": 3.2,
        "R2": 1.3,
        "omega": 0.27,
        "E0": 3.5e6,
    }
    original = CaseInputs1D(
        radius=1.0,
        cell_size=0.01,
        p_atm=101325.0,
        t_atm=288.15,
        mass_kg=1.23,
        rho_charge=1500.0,
        energy_j_per_kg=3.5e6,
        material_props=custom,
        max_cfl=0.2,
        end_time_s=1e-3,
        material_name="Custom",
        source_model=SOURCE_MODEL_IG,
    )
    from dataclasses import asdict
    from project_io import read_project, write_project_atomic

    with tempfile.TemporaryDirectory(prefix="ggui-audit-project-") as folder:
        project_path = str(Path(folder) / "custom.ggui.json")
        write_project_atomic(
            project_path,
            build_project(_minimal_3d(), probes={}, gui_state={}, inputs_1d=original),
        )
        loaded = read_project(project_path)
    file_props = loaded["inputs_1d"].material_props
    tab.set_case_inputs(asdict(loaded["inputs_1d"]))
    restored = tab.get_case_inputs()
    receivers = tab.btn_edit_comp.receivers(tab.btn_edit_comp.clicked)
    tab.edit_energy.setText("bad input")
    displayed = tab.charge_pressure_pa()
    try:
        collected = tab.get_case_inputs()
        collect_error = None
        collected_energy = collected.energy_j_per_kg
    except (TypeError, ValueError) as exc:
        collected_energy = None
        collect_error = f"{type(exc).__name__}: {exc}"
    catalog = tab.get_selected_material_properties()
    import ig_source_state as igs
    from tab_1d import ideal_gas_charge_pressure_pa

    fallback_energy = igs.CV_IDEAL_GAS * float(tab.spin_temp.value()) + float(catalog["E0"])
    fallback_pressure = ideal_gas_charge_pressure_pa(float(tab.spin_density.value()), fallback_energy)
    return {
        "file_A": file_props.get("A"),
        "file_R1": file_props.get("R1"),
        "file_omega": file_props.get("omega"),
        "restored_A": restored.material_props.get("A"),
        "restored_R1": restored.material_props.get("R1"),
        "restored_omega": restored.material_props.get("omega"),
        "edit_clicked_receivers": int(receivers),
        "malformed_energy_display_pressure_pa": displayed,
        "malformed_energy_getter": collect_error,
        "malformed_energy_value": collected_energy,
        "catalog_fallback_E0": catalog.get("E0"),
        "display_matches_catalog_fallback": displayed == fallback_pressure,
        "source_model_during_malformed_entry": tab.selected_source_model(),
    }


def _minimal_3d():
    from models import CaseInputs3D

    return CaseInputs3D(
        min_point=(0, 0, 0),
        max_point=(1, 1, 1),
        cell_size=0.1,
        charge_center=(0.5, 0.5, 0.5),
        charge_shape="Sphere",
        mass_kg=1.0,
        cylinder_radius=0.1,
        cylinder_axis="z",
        material_name="TNT",
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        p_atm=101325.0,
        t_atm=288.15,
        end_time_s=1e-3,
        delta_t=1e-7,
        write_interval_steps=10,
        cores=1,
    )


def main():
    evidence = {
        "commit": "74a03da02d9e3be7e97e8c8356e79e08ed678466",
        "python": sys.version,
    }
    steps = {
        "execution_plan": item_execution_plan,
        "completion_and_amr": item_completion_and_amr,
        "history_impulse": item_history_impulse,
        "conservation_factor": item_conservation_factor,
        "energy_and_atmosphere": item_energy_and_atmosphere,
        "ig_spacing": item_ig_spacing,
        "remap_package": item_remap_package,
        "custom_material_ui": item_custom_material_ui,
    }
    for name, func in steps.items():
        try:
            evidence[name] = {"ok": True, "result": func()}
        except Exception as exc:
            evidence[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    OUT.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(OUT)
    print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
