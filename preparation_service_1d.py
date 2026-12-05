"""Native 1D preparation, separated from Run.

The mesh and initial fields stay the existing blockMesh / setFields sequence.
The check script is chosen from the case source model: ideal-gas burst cases
gate on ``check_ig_source.sh``, and JWL cases gate on ``check_alpha_c4.sh``.
"""
from __future__ import annotations

from typing import Any, Callable, Optional
from uuid import uuid4

from models import is_ideal_gas_source
from preparation_service_2d import PreparationResult
from simulation_service import SimulationService
from wsl_runtime import WslCancelToken, run_wsl_command


def prepare_native_1d_case(
    inputs: Any,
    case_root: str,
    openfoam_bashrc: str,
    cancel_token: WslCancelToken,
    progress: Callable[[str], None],
) -> PreparationResult:
    """Generate one fresh 1D case and run mesh, setFields, and the source check."""
    if cancel_token.cancelled:
        return PreparationResult(ok=False, cancelled=True)
    service = SimulationService(base_projects_path=case_root, openfoam_bashrc=openfoam_bashrc)
    progress("Generating 1D case")
    name = service.make_case_name("Case_1D") + "_" + uuid4().hex[:8]
    case = service.generate_case(name, inputs)
    check = "check_ig_source.sh" if is_ideal_gas_source(inputs.source_model) else "check_alpha_c4.sh"
    commands = [
        ("Mesh", "blockMesh > log.blockMesh 2>&1"),
        ("Initial fields", "cp -r 0.orig/. 0/ && setFields > log.setFields 2>&1"),
        ("Source-cell check", f"bash ./{check} > log.sourceCheck 2>&1"),
    ]
    results = []
    for label, command in commands:
        if cancel_token.cancelled:
            return PreparationResult(ok=False, cancelled=True, payload={"case_dir": case})
        progress(label)
        result = run_wsl_command(
            case, command, openfoam_bashrc=openfoam_bashrc, cancel_token=cancel_token
        )
        results.append(result)
        if not result.ok:
            return PreparationResult(
                ok=False,
                cancelled=result.cancelled,
                failed_step=label,
                error=result.error or result.stderr or f"{label} failed; inspect case logs.",
                step_results=results,
                payload={"case_dir": case},
            )
    return PreparationResult(
        ok=True, step_results=results, payload={"case_dir": case, "inputs": inputs}
    )
