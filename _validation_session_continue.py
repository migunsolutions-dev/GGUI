"""Finish reconstruction, 2D From-1D remap, and a 3D case without fieldMinMax FPE."""
from __future__ import annotations

import json
import os
import subprocess
import sys

from axisymmetric_2d import FIXED_MESH, REMAP_SOURCE
from material_catalog import JWL_PARAMETERS, MATERIALS
from models import CaseInputs3D
from models_2d import CaseInputs2D, MappingSource2D, ProbePoint2D
from validation.session_runs import STATUS_COMPLETED, STATUS_FAILED, SessionRun, write_run_metadata
from viper_compare.ggui_run import generate_and_run
from wsl_runtime import build_case_command_argv

LOG = r"C:\VIPER_COMPARE\GGUI_AUTONOMOUS_AUDIT_20260905_023039\validation_session"
MANIFEST = os.path.join(LOG, "manifest.json")
TNT = {**MATERIALS["TNT"], **JWL_PARAMETERS["TNT"]}
HOB = 0.50
SRC_1D = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_1D_valRemap_20261113_152937"
SRC_2D = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_valDirect_20261113_152952"


def _run(case_dir: str, command: str) -> int:
    argv, _mapped, safe = build_case_command_argv(
        case_dir, command, openfoam_bashrc="/opt/openfoam9/etc/bashrc"
    )
    print("CMD", safe, flush=True)
    return subprocess.run(argv).returncode


def _ok(payload: dict) -> bool:
    return payload.get("returncode") == 0 and not payload.get("crashed")


def _meta(run_id, dimension, case_dir, status, **extra):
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
            charge_center=(
                (0.0, HOB, 0.0)
                if dimension == "2d"
                else ((0.50, 0.50, 0.50) if dimension == "3d" else (0.0, 0.0, 0.0))
            ),
            domain_radius=extra.get("domain_radius"),
            domain_height=extra.get("domain_height"),
            cell_size=extra.get("cell_size"),
            end_time_s=extra.get("end_time_s"),
            initialization_source=str(extra.get("initialization_source") or ""),
            source_model="JWL_DETONATION",
        ),
    )


def main() -> int:
    os.makedirs(LOG, exist_ok=True)
    print("reconstruct 2D Direct...", flush=True)
    rc = _run(SRC_2D, "reconstructPar -withZero >/dev/null 2>&1 || reconstructPar >/dev/null 2>&1 || true")
    print("reconstruct rc", rc, flush=True)
    _run(SRC_2D, "postProcess -func writeCellCentres -time '0:' >/dev/null 2>&1 || true")
    _meta(
        "2d-direct",
        "2d",
        SRC_2D,
        STATUS_COMPLETED,
        sequence=2,
        domain_radius=1.20,
        domain_height=1.20,
        cell_size=0.015,
        end_time_s=0.0012,
        initialization_source="Direct Charge",
    )

    print("2D From 1D...", flush=True)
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
        end_time_s=0.0003,
        delta_t=1.0e-8,
        adjust_time_step=True,
        write_control_type="adjustableRunTime",
        write_interval_time=1.5e-4,
        keep_openfoam_time_folders=True,
        cores=4,
        mesh_mode=FIXED_MESH,
        mapping=MappingSource2D(case_path=SRC_1D, time_mode="latest", mapped_radius=0.50),
        probes=(ProbePoint2D(name="G2D_R0.20", radius=0.20, height=HOB),),
        output_fields=("p", "rho", "T", "U", "alpha.c4"),
        enable_impulse=True,
        output_remap_data=True,
    )
    two = generate_and_run(prefix="Case_2D_valRemap", inputs=inputs, log_dir=LOG, watchdog=False)
    print(json.dumps({k: two.get(k) for k in ("case_dir", "returncode", "crashed", "wall_s")}, indent=2), flush=True)
    if two.get("case_dir"):
        _run(two["case_dir"], "reconstructPar -withZero >/dev/null 2>&1 || reconstructPar >/dev/null 2>&1 || true")
        _run(two["case_dir"], "postProcess -func writeCellCentres -time '0:' >/dev/null 2>&1 || true")
        _meta(
            "2d-remap",
            "2d",
            two["case_dir"],
            STATUS_COMPLETED if _ok(two) else STATUS_FAILED,
            sequence=1,
            domain_radius=1.20,
            domain_height=1.20,
            cell_size=0.015,
            end_time_s=0.0003,
            initialization_source="From 1D",
        )

    print("3D Center of Charge, no fieldMinMax...", flush=True)
    three_in = CaseInputs3D(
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
        end_time_s=0.0006,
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
        enable_post_processing=False,
        keep_openfoam_time_folders=True,
        write_control_type="adjustableRunTime",
        write_interval_time=2.0e-4,
        probe_points=((0.70, 0.50, 0.50), (0.80, 0.50, 0.50)),
        probe_fields=("p",),
    )
    three = generate_and_run(prefix="Case_3D_valDirect", inputs=three_in, log_dir=LOG, watchdog=False)
    print(json.dumps({k: three.get(k) for k in ("case_dir", "returncode", "crashed", "wall_s")}, indent=2), flush=True)
    if three.get("case_dir") and _ok(three):
        _run(three["case_dir"], "reconstructPar -withZero >/dev/null 2>&1 || reconstructPar >/dev/null 2>&1 || true")
        _meta(
            "3d-direct",
            "3d",
            three["case_dir"],
            STATUS_COMPLETED,
            sequence=1,
            domain_radius=1.00,
            domain_height=1.00,
            cell_size=0.05,
            end_time_s=0.0006,
            initialization_source="Direct Charge",
        )
    elif three.get("case_dir"):
        _meta(
            "3d-direct",
            "3d",
            three["case_dir"],
            STATUS_FAILED,
            sequence=1,
            domain_radius=1.00,
            cell_size=0.05,
            end_time_s=0.0006,
            initialization_source="Direct Charge",
        )

    _meta(
        "1d-remap",
        "1d",
        SRC_1D,
        STATUS_COMPLETED,
        sequence=1,
        domain_radius=0.50,
        cell_size=0.005,
        end_time_s=0.010,
    )
    manifest = {
        "hob_m": HOB,
        "detonation_height_m": HOB,
        "runs": [
            {"run_id": "1d-remap", "dimension": "1d", "case_dir": SRC_1D, "status": STATUS_COMPLETED},
            {
                "run_id": "2d-remap",
                "dimension": "2d",
                "case_dir": two.get("case_dir"),
                "status": STATUS_COMPLETED if _ok(two) else STATUS_FAILED,
                "returncode": two.get("returncode"),
                "crashed": two.get("crashed"),
            },
            {"run_id": "2d-direct", "dimension": "2d", "case_dir": SRC_2D, "status": STATUS_COMPLETED},
            {
                "run_id": "3d-direct",
                "dimension": "3d",
                "case_dir": three.get("case_dir"),
                "status": STATUS_COMPLETED if _ok(three) else STATUS_FAILED,
                "returncode": three.get("returncode"),
                "crashed": three.get("crashed"),
            },
        ],
    }
    with open(MANIFEST, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
        handle.write("\n")
    print("wrote", MANIFEST, flush=True)
    return 0 if _ok(two) else 1


if __name__ == "__main__":
    sys.exit(main())
