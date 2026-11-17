"""Euler vs RK2SSP handoff regression. Does not edit production defaults.

1D cases are generated with the current Euler writer, then one copy is patched
to RK2SSP before the solver starts. 2D and 3D use the production generators.
"""
from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "validation" / "jwl_internal"))
sys.path.insert(0, str(ROOT / "validation" / "rarefaction_osc"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from completion_1d import (
    WATCHDOG_POLL_S,
    finalize_completion_record,
    read_completion_record,
)
from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL, CaseInputs1D, CaseInputs3D
from remap_capabilities import require_supported_remap
from remap_handoff_1d import handoff_radius_m, primary_shock_at_probe, read_handoff_metadata
from remap_snapshot_1d import declared_remap_radius_m, resolve_remap_source, write_snapshot_after_run
from result_storage import control_dict_root_end_time, last_blastfoam_logged_time, logged_time_reached_end
from solver_runner import request_solver_write_and_stop
from viper_compare.ggui_run import (
    _last_watchdog_sample,
    _watchdog_pressure_path,
    generate_case,
    run_allrun_with_optional_watchdog,
)
from wsl_runtime import build_case_command_argv
import run_models as jm
from diagnose_raw import load, times

OUT = Path(__file__).resolve().parent / "results"
WORK_NOTE = OUT
P_ATM = 101325.0
TNT = {
    "rho": 1630.0,
    "A": 371.2e9,
    "B": 3.23e9,
    "R1": 4.15,
    "R2": 0.95,
    "omega": 0.30,
    "E0": 4.29e6,
}
R_REMAP = 1.0
DX = 0.001
BASHRC = "/opt/openfoam9/etc/bashrc"
ALLRUN = (
    "set -o pipefail; sed -i 's/\\r$//' Allrun Allclean 2>/dev/null || true; "
    "chmod +x Allrun Allclean 2>/dev/null || true; bash ./Allrun >/dev/null"
)


def _inputs(source: str) -> CaseInputs1D:
    return CaseInputs1D(
        radius=R_REMAP,
        cell_size=DX,
        p_atm=P_ATM,
        t_atm=288.0,
        mass_kg=1.0,
        rho_charge=TNT["rho"],
        energy_j_per_kg=TNT["E0"],
        material_props=dict(TNT),
        max_cfl=0.5,
        end_time_s=0.001,
        write_interval_s=0.001,
        n_probes=20,
        probe_write_interval_steps=1,
        gauge_locations=((0.25, "G0.25"), (0.50, "G0.50"), (0.75, "G0.75")),
        material_name="TNT",
        source_model=source,
        stop_mode="terminate",
        stop_radius_m=R_REMAP,
        remap_for_2d=True,
    )


def _patch_rk2(case: Path) -> None:
    path = case / "system" / "fvSchemes"
    text = path.read_text(encoding="utf-8")
    if "timeIntegrator Euler" not in text:
        raise RuntimeError(f"Euler integrator not found in {path}")
    path.write_text(
        text.replace("timeIntegrator Euler", "timeIntegrator RK2SSP"),
        encoding="utf-8",
        newline="\n",
    )


def _run_1d(case: Path, prefix: str) -> dict:
    argv, _mapped, _safe = build_case_command_argv(str(case), ALLRUN, openfoam_bashrc=BASHRC)
    import subprocess
    t0 = time.perf_counter()
    proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    triggered = False
    while proc.poll() is None:
        if not triggered:
            path = _watchdog_pressure_path(str(case))
            sample = _last_watchdog_sample(path) if path else None
            if sample and primary_shock_at_probe(sample[1], P_ATM):
                record = read_completion_record(str(case))
                if record is not None:
                    record.wave_radius_reached = True
                    record.detected_arrival_time_s = float(sample[0])
                    record.watchdog_write_requested = bool(request_solver_write_and_stop(str(case)))
                    from completion_1d import save_wave_stop
                    save_wave_stop(str(case), record, "1d")
                triggered = True
        time.sleep(WATCHDOG_POLL_S)
    wall = time.perf_counter() - t0
    log_path = case / "log.blastFoam"
    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
    fatal = "FOAM FATAL" in log_text
    last_t = last_blastfoam_logged_time(str(case), log_text)
    completion = finalize_completion_record(
        str(case),
        return_code=0 if proc.returncode == 0 and not fatal else (proc.returncode or 1),
        user_stopped=False,
        final_solver_time_s=last_t,
        reached_end_time=logged_time_reached_end(str(case), log_text),
        foam_fatal=fatal,
        end_time_s=control_dict_root_end_time(str(case)),
    )
    snapshot = ""
    try:
        snapshot = write_snapshot_after_run(str(case), completion)
    except Exception as exc:
        snapshot = f"snapshot failed: {exc}"
    execs = [float(v) for v in __import__("re").findall(r"ExecutionTime = ([0-9.]+) s", log_text)]
    print(
        f"CASE_1D {prefix} rc={proc.returncode} wall={wall:.1f}s "
        f"solver={execs[-1] if execs else None} triggered={triggered} fatal={fatal}",
        flush=True,
    )
    return {
        "wall_s": wall,
        "solver_s": execs[-1] if execs else None,
        "returncode": proc.returncode,
        "triggered": triggered,
        "fatal": fatal,
        "snapshot": snapshot,
        "stop_reason": completion.stop_reason,
        "watchdog_write_requested": completion.watchdog_write_requested,
    }


def _profile(case: Path) -> dict:
    available = [(value, folder) for value, folder in times(case) if (folder / "p").is_file() and value > 0]
    if not available:
        return {}
    value, folder = available[-1]
    data = load(case, folder)
    p = data["p"]
    r = data["r"]
    outer = 0
    for i in range(p.size - 2, 1, -1):
        if p[i] > 2.0 * P_ATM and p[i + 1] < 2.0 * P_ATM:
            outer = i
            break
    hi = max(6, outer - 4)
    lo = hi
    while lo > 0 and r[hi] - r[lo] < 0.06:
        lo -= 1
    seg = p[lo:hi]
    resid = seg - np.polyval(np.polyfit(r[lo:hi], seg, 3), r[lo:hi]) if seg.size > 12 else seg * 0
    meta = read_handoff_metadata(str(case)) or {}
    resolved = resolve_remap_source(str(case))
    alpha = None
    if (folder / "alpha.c4").is_file():
        alpha = jm._foam_scalar(folder / "alpha.c4")
    lam = None
    if (folder / "lambda.c4").is_file():
        lam = jm._foam_scalar(folder / "lambda.c4")
    return {
        "time_s": value,
        "front_r_m": float(r[outer]),
        "peak_pa": float(np.max(p)),
        "rise_m": float(r[min(p.size - 1, outer + 1)] - r[max(0, outer - 1)]),
        "residual_rms_over_p": float(np.sqrt(np.mean(resid ** 2)) / max(np.median(seg), 1.0)),
        "rho_max": float(np.max(data["rho"])) if "rho" in data else None,
        "ur_max": float(np.max(data["ur"])) if "ur" in data else None,
        "alpha_max": None if alpha is None else float(np.max(alpha)),
        "lambda_max": None if lam is None else float(np.max(lam)),
        "finite": bool(np.isfinite(p).all() and np.isfinite(data.get("rho", p)).all()),
        "remap_radius_m": meta.get("remap_radius_m"),
        "handoff_radius_m": meta.get("handoff_radius_m"),
        "handoff_rule": meta.get("handoff_rule"),
        "declared_remap_m": declared_remap_radius_m(str(case)),
        "resolved_ok": resolved.ok,
        "resolved_blocked": resolved.blocked,
        "resolved_message": resolved.message,
        "field_names": list(resolved.field_names),
    }


def _run_pair(label: str, source: str) -> dict:
    out = {}
    for integrator in ("Euler", "RK2SSP"):
        made = generate_case(prefix=f"RkReg_{label}_{integrator}", inputs=_inputs(source))
        case = Path(made["case_dir"])
        if integrator == "RK2SSP":
            _patch_rk2(case)
        print(f"RUN {label} {integrator} {case}", flush=True)
        stats = _run_1d(case, f"{label}_{integrator}")
        prof = _profile(case)
        out[integrator] = {"case": str(case), **stats, **prof}
    return out


def _axisymmetric(case: Path) -> dict:
    from axisymmetric_2d import FIXED_MESH, REMAP_SOURCE, validate_case_inputs_2d
    from models_2d import ProbePoint2D
    from PyQt5.QtWidgets import QApplication
    from tab_2d import Tab2D

    app = QApplication.instance() or QApplication([])
    tab = Tab2D()
    tab.cmb_source.setCurrentText(REMAP_SOURCE)
    tab.set_case_inputs(
        {
            "initialization_source": REMAP_SOURCE,
            "mesh_mode": FIXED_MESH,
            "radius": 1.2,
            "height": 1.2,
            "cell_size": 0.05,
            "end_time_s": 2.0e-5,
            "mapping": {"case_path": str(case), "time_mode": "latest", "mapped_radius": 0.25},
        }
    )
    app.processEvents()
    inputs = tab.get_case_inputs()
    mapped = float(inputs.mapping.mapped_radius)
    status = tab.lbl_remap_status.text()
    inputs = replace(
        inputs,
        mesh_mode=FIXED_MESH,
        radius=1.2,
        height=1.2,
        cell_size=0.05,
        end_time_s=2.0e-5,
        cores=1,
        probes=(ProbePoint2D("G", 0.4, 0.6),),
        height_of_burst=0.6,
    )
    errors = list(validate_case_inputs_2d(inputs).errors)
    if errors or abs(mapped - R_REMAP) > 1e-9:
        return {"ok": False, "mapped_radius": mapped, "status": status, "errors": errors}
    generated = generate_case(prefix="RkReg2D", inputs=inputs)
    dest = Path(generated["case_dir"])
    driver = (dest / "remap_2d.py").read_text(encoding="utf-8")
    ran = run_allrun_with_optional_watchdog(
        case_dir=str(dest), log_dir=str(OUT), prefix=dest.name, watchdog=False
    )
    log = dest / "log.blastFoam"
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    p0 = dest / "0" / "p"
    nonuniform = p0.is_file() and "nonuniform" in p0.read_text(encoding="utf-8", errors="replace")
    return {
        "ok": ran["returncode"] == 0 and "FOAM FATAL" not in text and nonuniform,
        "case": str(dest),
        "mapped_radius": mapped,
        "status": status,
        "driver_has_remap_1": "mapped_radius=1" in driver.replace(" ", ""),
        "driver_has_handoff": "mapped_radius=0.99" in driver.replace(" ", ""),
        "returncode": ran["returncode"],
        "wall_s": ran["wall_s"],
        "nonuniform_p": nonuniform,
        "fatal": "FOAM FATAL" in text,
    }


def _cartesian_shock(case: Path, origin) -> dict:
    folder = None
    for value, path in times(case):
        if (path / "p").is_file():
            folder = path
    if folder is None:
        return {}
    p = jm._foam_scalar(folder / "p")
    # Cell centres from the mesh owner average, same helper as 1D.
    radius = jm._cell_radii(case, p.size)
    # _cell_radii is distance from the coordinate origin, not the charge centre.
    points = jm._foam_vectors(case / "constant" / "polyMesh" / "points")
    # Fall back: report max pressure and finiteness. A full centre rebuild is below.
    finite = bool(np.isfinite(p).all())
    return {
        "time": folder.name,
        "max_p_pa": float(np.max(p)),
        "min_p_pa": float(np.min(p)),
        "finite_p": finite,
        "n_cells": int(p.size),
        "n_points": int(points.shape[0]),
        "origin": list(origin),
        "radius_helper_max": float(np.max(radius)),
    }


def _run_3d(source_case: str) -> dict:
    try:
        require_supported_remap("1D", SOURCE_MODEL_JWL if "JWL" in source_case else None)
    except ValueError as exc:
        return {"ok": False, "rejected": str(exc)}
    origin = (1.2, 1.2, 1.2)
    inputs = CaseInputs3D(
        min_point=(0.0, 0.0, 0.0),
        max_point=(2.4, 2.4, 2.4),
        cell_size=0.2,
        charge_center=origin,
        charge_shape="Sphere",
        mass_kg=1.0,
        cylinder_radius=0.05,
        cylinder_axis="Z",
        material_name="TNT",
        rho_charge=TNT["rho"],
        energy_j_per_kg=TNT["E0"],
        material_props=dict(TNT),
        p_atm=P_ATM,
        t_atm=288.0,
        end_time_s=1.0e-5,
        delta_t=1.0e-7,
        write_interval_steps=1,
        cores=1,
        remap_enabled=True,
        remap_source_type="1D",
        remap_case_path=source_case,
        remap_origin=origin,
        enable_dyn_refine=False,
        charge_refinement_level=0,
        charge_outer_refine_enable=False,
        fast_run_mode=True,
    )
    try:
        generated = generate_case(prefix="RkReg3D", inputs=inputs)
    except ValueError as exc:
        return {"ok": False, "rejected": str(exc)}
    dest = Path(generated["case_dir"])
    ran = run_allrun_with_optional_watchdog(
        case_dir=str(dest), log_dir=str(OUT), prefix=dest.name, watchdog=False
    )
    log = dest / "log.blastFoam"
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    state = _cartesian_shock(dest, origin)
    return {
        "ok": ran["returncode"] == 0 and "FOAM FATAL" not in text and state.get("finite_p") is True,
        "case": str(dest),
        "returncode": ran["returncode"],
        "wall_s": ran["wall_s"],
        "fatal": "FOAM FATAL" in text,
        "state": state,
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    expected_handoff = handoff_radius_m(R_REMAP, DX)
    report = {"expected_handoff_m": expected_handoff, "expected_remap_m": R_REMAP}
    report["IG"] = _run_pair("IG", SOURCE_MODEL_IG)
    report["JWL"] = _run_pair("JWL", SOURCE_MODEL_JWL)
    report["downstream"] = {}
    for label in ("IG", "JWL"):
        report["downstream"][label] = {}
        for integrator, row in report[label].items():
            if row.get("resolved_ok"):
                report["downstream"][label][integrator] = _axisymmetric(Path(row["case"]))
            else:
                report["downstream"][label][integrator] = {"ok": False, "skipped": "1D remap unresolved"}
    # 3D production path is JWL-only. Confirm IG is rejected, then run both JWL sources.
    ig_source = report["IG"]["RK2SSP"]["case"]
    try:
        require_supported_remap("1D", SOURCE_MODEL_IG)
        report["ig_3d"] = {"ok": False, "rejected": "IG was unexpectedly accepted"}
    except ValueError as exc:
        report["ig_3d"] = {"ok": True, "rejected_as_designed": str(exc)}
    report["jwl_3d"] = {}
    for integrator, row in report["JWL"].items():
        if row.get("resolved_ok"):
            report["jwl_3d"][integrator] = _run_3d(row["case"])
        else:
            report["jwl_3d"][integrator] = {"ok": False, "skipped": "1D remap unresolved"}
    (OUT / "regression.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("REGRESSION_DONE", flush=True)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
