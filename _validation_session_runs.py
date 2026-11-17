"""Short 1D/2D/3D validation cases. Detonation is at the charge centre."""
from __future__ import annotations

import json
import os
import sys
import time

from axisymmetric_2d import DIRECT_SOURCE, FIXED_MESH, REMAP_SOURCE
from material_catalog import JWL_PARAMETERS, MATERIALS
from models import BOUNDARY_1D_TERMINATE, CaseInputs1D, CaseInputs3D, RUN_MODE_TERMINATE
from models_2d import CaseInputs2D, MappingSource2D, ProbePoint2D
from validation.session_runs import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    SessionRun,
    write_run_metadata,
)
from viper_compare.ggui_run import WORK, generate_and_run
from wsl_runtime import build_case_command_argv

LOG = r"C:\VIPER_COMPARE\GGUI_AUTONOMOUS_AUDIT_20260905_023039\validation_session"
MANIFEST = os.path.join(LOG, "manifest.json")
TNT = {**MATERIALS["TNT"], **JWL_PARAMETERS["TNT"]}
HOB = 0.50  # charge-centre height; detonation is the same point


def _tnt_1d(*, remap: bool, radius: float, prefix: str) -> dict:
    inputs = CaseInputs1D(
        radius=radius,
        cell_size=0.005,
        p_atm=101325.0,
        t_atm=288.15,
        mass_kg=1.0,
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        material_props=dict(TNT),
        max_cfl=0.50,
        end_time_s=0.010,
        write_interval_s=0.0,
        n_probes=40,
        probe_write_interval_steps=1,
        right_boundary=BOUNDARY_1D_TERMINATE,
        probe_fields=("p", "impulse"),
        enable_impulse=True,
        material_name="TNT",
        stop_mode=RUN_MODE_TERMINATE,
        stop_radius_m=radius,
        remap_for_2d=remap,
        source_model="JWL_DETONATION",
    )
    return generate_and_run(prefix=prefix, inputs=inputs, log_dir=LOG)


def _tnt_2d_direct() -> dict:
    probes = tuple(
        ProbePoint2D(name=f"G2D_R{r:.2f}", radius=r, height=HOB)
        for r in (0.10, 0.20, 0.30, 0.40, 0.50, 0.70, 0.90)
    )
    inputs = CaseInputs2D(
        radius=1.20,
        height=1.20,
        cell_size=0.015,
        initialization_source=DIRECT_SOURCE,
        source_model="JWL_DETONATION",
        charge_shape="Sphere",
        charge_center_r=0.0,
        height_of_burst=HOB,
        detonation_radius=0.0,
        detonation_height=HOB,
        mass_kg=1.0,
        material_name="TNT",
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        material_props=dict(TNT),
        p_atm=101325.0,
        t_atm=288.15,
        outer_boundary="Open",
        top_boundary="Open",
        bottom_boundary="Open",
        max_co=0.50,
        end_time_s=0.0012,
        delta_t=1.0e-8,
        adjust_time_step=True,
        write_control_type="adjustableRunTime",
        write_interval_time=2.0e-4,
        keep_openfoam_time_folders=True,
        cores=4,
        mesh_mode=FIXED_MESH,
        probes=probes,
        output_fields=("p", "rho", "T", "U", "alpha.c4"),
        enable_impulse=True,
    )
    result = generate_and_run(prefix="Case_2D_valDirect", inputs=inputs, log_dir=LOG, watchdog=False)
    _write_cell_centres(result.get("case_dir") or "")
    return result


def _tnt_2d_from_1d(source_1d: str) -> dict:
    inputs = CaseInputs2D(
        radius=1.20,
        height=1.20,
        cell_size=0.015,
        initialization_source=REMAP_SOURCE,
        source_model="JWL_DETONATION",
        charge_shape="Sphere",
        charge_center_r=0.0,
        height_of_burst=HOB,
        detonation_radius=0.0,
        detonation_height=HOB,
        mass_kg=1.0,
        material_name="TNT",
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        material_props=dict(TNT),
        p_atm=101325.0,
        t_atm=288.15,
        outer_boundary="Open",
        top_boundary="Open",
        bottom_boundary="Open",
        max_co=0.50,
        end_time_s=0.0004,
        delta_t=1.0e-8,
        adjust_time_step=True,
        write_control_type="adjustableRunTime",
        write_interval_time=2.0e-4,
        keep_openfoam_time_folders=True,
        cores=4,
        mesh_mode=FIXED_MESH,
        mapping=MappingSource2D(
            case_path=source_1d,
            time_mode="latest",
            mapped_radius=0.50,
        ),
        probes=(
            ProbePoint2D(name="G2D_R0.20", radius=0.20, height=HOB),
            ProbePoint2D(name="G2D_R0.40", radius=0.40, height=HOB),
        ),
        output_fields=("p", "rho", "T", "U", "alpha.c4"),
        enable_impulse=True,
        output_remap_data=True,
    )
    result = generate_and_run(prefix="Case_2D_valRemap", inputs=inputs, log_dir=LOG, watchdog=False)
    _write_cell_centres(result.get("case_dir") or "")
    return result


def _tnt_3d() -> dict:
    inputs = CaseInputs3D(
        min_point=(0.0, 0.0, 0.0),
        max_point=(1.00, 1.00, 1.00),
        cell_size=0.05,
        charge_center=(0.50, 0.50, 0.50),
        charge_shape="Sphere",
        mass_kg=1.0,
        cylinder_radius=0.0527,
        cylinder_axis="Z",
        material_name="TNT",
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        p_atm=101325.0,
        t_atm=288.15,
        end_time_s=0.0008,
        delta_t=1.0e-8,
        write_interval_steps=50,
        cores=4,
        cfl_value=0.50,
        material_props=dict(TNT),
        enable_dyn_refine=True,
        enable_local_refinement=True,
        dyn_refine_max=1,
        charge_seed_mode="Auto",
        charge_outer_refine_enable=False,
        ignition_mode="Center of Charge",
        initiation_point=None,
        fast_run_mode=True,
        enable_post_processing=True,
        keep_openfoam_time_folders=True,
        write_control_type="adjustableRunTime",
        write_interval_time=2.0e-4,
        probe_points=((0.70, 0.50, 0.50), (0.80, 0.50, 0.50), (0.90, 0.50, 0.50)),
        probe_fields=("p", "impulse"),
    )
    return generate_and_run(prefix="Case_3D_valDirect", inputs=inputs, log_dir=LOG, watchdog=False)


def _write_cell_centres(case_dir: str) -> None:
    if not case_dir or not os.path.isdir(case_dir):
        return
    argv, _mapped, _safe = build_case_command_argv(
        case_dir,
        "postProcess -func writeCellCentres -time '0:' >/dev/null 2>&1 || true",
        openfoam_bashrc="/opt/openfoam9/etc/bashrc",
    )
    import subprocess

    subprocess.run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _record(run_id: str, dimension: str, payload: dict, **extra) -> dict:
    case_dir = payload.get("case_dir") or ""
    rc = payload.get("returncode")
    ok = rc == 0 and not payload.get("crashed")
    status = STATUS_COMPLETED if ok else STATUS_FAILED
    rec = {
        "run_id": run_id,
        "dimension": dimension,
        "case_dir": case_dir,
        "status": status,
        "returncode": payload.get("returncode"),
        "crashed": payload.get("crashed"),
        "wall_s": payload.get("wall_s"),
        **extra,
    }
    if case_dir:
        write_run_metadata(
            case_dir,
            SessionRun(
                run_id=run_id,
                sequence=int(extra.get("sequence") or 1),
                dimension=dimension,
                case_dir=case_dir,
                status=status,
                mass_kg=1.0,
                material_name="TNT",
                p_atm=101325.0,
                hob_m=HOB if dimension in ("2d", "3d") else None,
                charge_center=(0.0, HOB, 0.0) if dimension == "2d" else (
                    (0.50, 0.50, 0.50) if dimension == "3d" else (0.0, 0.0, 0.0)
                ),
                domain_radius=extra.get("domain_radius"),
                domain_height=extra.get("domain_height"),
                cell_size=extra.get("cell_size"),
                end_time_s=extra.get("end_time_s"),
                initialization_source=str(extra.get("initialization_source") or ""),
                source_model="JWL_DETONATION",
            ),
        )
    return rec


def main() -> int:
    os.makedirs(LOG, exist_ok=True)
    summary = {"hob_m": HOB, "detonation_height_m": HOB, "runs": []}
    print("1D remap precursor...", flush=True)
    one = _tnt_1d(remap=True, radius=0.50, prefix="Case_1D_valRemap")
    summary["runs"].append(
        _record(
            "1d-remap",
            "1d",
            one,
            sequence=1,
            domain_radius=0.50,
            cell_size=0.005,
            end_time_s=0.010,
            initialization_source="",
            remap_for_2d=True,
        )
    )
    print(json.dumps(summary["runs"][-1], indent=2), flush=True)
    src = one.get("case_dir") or ""
    if int(one.get("returncode") or 1) == 0 and src:
        print("2D From 1D remap...", flush=True)
        two_r = _tnt_2d_from_1d(src)
        summary["runs"].append(
            _record(
                "2d-remap",
                "2d",
                two_r,
                sequence=1,
                domain_radius=1.20,
                domain_height=1.20,
                cell_size=0.015,
                end_time_s=0.0004,
                initialization_source="From 1D",
                mapped_radius=0.50,
            )
        )
        print(json.dumps(summary["runs"][-1], indent=2), flush=True)
    print("2D Direct Charge, detonation at HOB...", flush=True)
    two_d = _tnt_2d_direct()
    summary["runs"].append(
        _record(
            "2d-direct",
            "2d",
            two_d,
            sequence=2,
            domain_radius=1.20,
            domain_height=1.20,
            cell_size=0.015,
            end_time_s=0.0012,
            initialization_source="Direct Charge",
        )
    )
    print(json.dumps(summary["runs"][-1], indent=2), flush=True)
    print("3D Direct Charge, Center of Charge...", flush=True)
    three = _tnt_3d()
    summary["runs"].append(
        _record(
            "3d-direct",
            "3d",
            three,
            sequence=1,
            domain_radius=1.20,
            domain_height=1.20,
            cell_size=0.05,
            end_time_s=0.0008,
            initialization_source="Direct Charge",
        )
    )
    print(json.dumps(summary["runs"][-1], indent=2), flush=True)
    with open(MANIFEST, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2)
        handle.write("\n")
    print("wrote", MANIFEST, flush=True)
    failed = [r for r in summary["runs"] if r["status"] != STATUS_COMPLETED]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
