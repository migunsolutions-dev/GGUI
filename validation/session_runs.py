"""In-memory validation runs for one application session.

A later solve must not erase an earlier run, and a resume must not create a
second entry. Cross-restart persistence is intentionally out of scope.
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from dataclasses import asdict, dataclass, replace
from typing import Any, Dict, Optional, Sequence, Tuple

META_NAME = "ggui_session_run.json"

STATUS_RUNNING = "running"
STATUS_INTERRUPTED = "interrupted"
STATUS_FAILED = "failed"
STATUS_COMPLETED = "completed"


@dataclass(frozen=True)
class SessionRun:
    run_id: str
    sequence: int
    dimension: str
    case_dir: str
    status: str
    mass_kg: Optional[float] = None
    material_name: str = ""
    p_atm: float = 101325.0
    hob_m: Optional[float] = None
    charge_center: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    domain_radius: Optional[float] = None
    domain_height: Optional[float] = None
    cell_size: Optional[float] = None
    end_time_s: Optional[float] = None
    initialization_source: str = ""
    source_model: str = ""
    origin_case_dir: str = ""

    def label(self) -> str:
        parts = []
        if self.material_name:
            parts.append(self.material_name)
        if self.mass_kg is not None and self.mass_kg > 0.0:
            parts.append(f"{float(self.mass_kg):.4g} kg")
        detail = ", ".join(parts)
        head = f"{self.dimension.upper()} run {int(self.sequence)}"
        return f"{head} — {detail}" if detail else head

    def list_label(self) -> str:
        """List text: identity once, status once."""
        name = self.label()
        status = str(self.status or "").strip()
        return f"{name} [{status}]" if status else name


def new_run_id() -> str:
    return uuid.uuid4().hex[:12]


def next_sequence(runs: Sequence[SessionRun], dimension: str) -> int:
    wanted = str(dimension).strip().lower()
    return 1 + sum(1 for run in runs if run.dimension == wanted)


def find_run(runs: Sequence[SessionRun], case_dir: str) -> Optional[SessionRun]:
    key = os.path.normcase(os.path.normpath(case_dir or ""))
    if not key:
        return None
    exact = [
        run for run in runs
        if run.case_dir and os.path.normcase(os.path.normpath(run.case_dir)) == key
    ]
    if exact:
        return exact[-1]
    for run in runs:
        origin = run.origin_case_dir
        if origin and os.path.normcase(os.path.normpath(origin)) == key:
            return run
    return None


def write_run_metadata(case_dir: str, run: SessionRun) -> None:
    if not case_dir:
        return
    payload = asdict(run)
    payload["charge_center"] = list(run.charge_center)
    path = os.path.join(case_dir, META_NAME)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def read_run_metadata(case_dir: str) -> Dict[str, Any]:
    path = os.path.join(case_dir or "", META_NAME)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def archive_results(case_dir: str) -> Optional[str]:
    """Copy probe histories and logs aside before a new solve reuses this case.

    Returns the archive directory, or None when there is nothing to keep.
    The live case is left in place for the new solve.
    """
    case_dir = os.path.normpath(case_dir or "")
    post = os.path.join(case_dir, "postProcessing")
    if not os.path.isdir(post):
        return None
    dest = case_dir + "_kept"
    index = 1
    while os.path.exists(dest):
        index += 1
        dest = f"{case_dir}_kept_{index}"
    os.makedirs(dest)
    shutil.copytree(post, os.path.join(dest, "postProcessing"))
    for name in os.listdir(case_dir):
        src = os.path.join(case_dir, name)
        if not os.path.isfile(src):
            continue
        if name.startswith("log.") or name.startswith("ggui_") or name == "case_2d.json":
            shutil.copy2(src, os.path.join(dest, name))
    control = os.path.join(case_dir, "system", "controlDict")
    if os.path.isfile(control):
        system = os.path.join(dest, "system")
        os.makedirs(system, exist_ok=True)
        shutil.copy2(control, os.path.join(system, "controlDict"))
    return dest


def retarget(run: SessionRun, case_dir: str) -> SessionRun:
    origin = run.origin_case_dir or run.case_dir
    return replace(run, case_dir=case_dir, origin_case_dir=origin)
