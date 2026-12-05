"""Where the front sits between mesh updates, on the level-4 hemisphere.

Open question: around 10 µs, where the saved write shows a ground lead of
about 0.12 h0, does the front stay inside the level-4 outer face on the steps
that do not update the mesh?

The case is a copy of hemi_ref_L4. endTime is 12 µs and fields are written
every step. The charge, the level-4 seed, and the AMR settings are unchanged.
hemi_ref_L4 itself is not modified. This is one charge and one early window.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from stage2_remaining_measures import load_mesh, sector_report
from wsl_runtime import run_wsl_command

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
SOURCE = "hemi_ref_L4"
DEST = "hemi_front_steps"
END_TIME = "1.2e-05"
WINDOW = (8.0e-6, 1.2e-5)
MIN_LEVEL4 = 4000
REPORT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage2_front_between.json")
SAME_FILES = (
    os.path.join("constant", "dynamicMeshDict"),
    os.path.join("constant", "phaseProperties"),
    os.path.join("system", "fvSchemes"),
    os.path.join("system", "fvSolution"),
    os.path.join("system", "setFieldsDict"),
)


def _hash(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()[:16]


def _level4_count(case_dir: str) -> int:
    path = os.path.join(case_dir, "0", "polyMesh", "cellLevel")
    count = 0
    started = False
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            if not started:
                if stripped == "(":
                    started = True
                continue
            if stripped == ")":
                break
            if stripped == "4":
                count += 1
    return count


def prepare() -> dict:
    src = os.path.join(ROOT, SOURCE)
    dest = os.path.join(ROOT, DEST)
    if os.path.isdir(dest):
        raise SystemExit(f"{DEST} already exists; not overwriting")
    os.makedirs(dest)
    for name in ("0", "constant", "system"):
        shutil.copytree(os.path.join(src, name), os.path.join(dest, name))
    level4 = _level4_count(dest)
    if level4 < MIN_LEVEL4:
        raise SystemExit(f"startup level-4 count is {level4}, below {MIN_LEVEL4}")
    control_path = os.path.join(dest, "system", "controlDict")
    text = open(control_path, encoding="utf-8", errors="replace").read()
    original = text
    text, n_end = re.subn(r"endTime\s+0\.0001\s*;", f"endTime {END_TIME};", text, count=1)
    text, n_control = re.subn(
        r"writeControl\s+adjustableRunTime\s*;",
        "writeControl timeStep;",
        text,
        count=1,
    )
    text, n_interval = re.subn(r"writeInterval\s+1e-05\s*;", "writeInterval 1;", text, count=1)
    if (n_end, n_control, n_interval) != (1, 1, 1) or text == original:
        raise SystemExit("controlDict did not have the expected end time and write settings")
    with open(control_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    same = {
        rel: _hash(os.path.join(src, rel)) == _hash(os.path.join(dest, rel))
        for rel in SAME_FILES
    }
    if not all(same.values()):
        raise SystemExit(f"copied physics files differ from {SOURCE}: {same}")
    return {"level4_at_start": level4, "physics_files_match_source": same}


def _finished(case_dir: str) -> bool:
    path = os.path.join(case_dir, "log.blastFoam")
    if not os.path.isfile(path):
        return False
    tail = open(path, encoding="utf-8", errors="replace").read()[-2000:]
    return "\nEnd\n" in tail or tail.rstrip().endswith("End")


def solve() -> dict:
    case_dir = os.path.join(ROOT, DEST)
    if _finished(case_dir):
        return {"skipped": True}
    result = run_wsl_command(
        case_dir,
        "blastFoam > log.blastFoam 2>&1",
        timeout_s=900,
    )
    return {
        "ok": result.ok,
        "exit_code": result.exit_code,
        "timed_out": result.timed_out,
        "error": result.error,
    }


def _step_marks(case_dir: str):
    """Return saved-time -> whether that step logged a refine or unrefine."""
    log_path = os.path.join(case_dir, "log.blastFoam")
    marks = {}
    current = None
    changed = False
    with open(log_path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("Time ="):
                if current is not None:
                    marks[current] = changed
                current = float(line.split("=", 1)[1])
                changed = False
            elif line.startswith("Refined from") or line.startswith("Unrefined from"):
                changed = True
    if current is not None:
        marks[current] = changed
    return marks


def measure() -> dict:
    case_dir = os.path.join(ROOT, DEST)
    marks = _step_marks(case_dir)
    names = []
    for name in os.listdir(case_dir):
        try:
            value = float(name)
        except ValueError:
            continue
        if WINDOW[0] <= value <= WINDOW[1] and os.path.isdir(os.path.join(case_dir, name, "polyMesh")):
            names.append((value, name))
    names.sort()
    rows = []
    outside_between = 0
    outside_update = 0
    min_between = None
    min_update = None
    for value, name in names:
        mesh = load_mesh(os.path.join(case_dir, name))
        ground = sector_report(mesh, "ground")
        changed = marks.get(value, False)
        lead = ground["lead_face_h0"]
        outside = ground["front_outside_level4_face"]
        if changed:
            outside_update += int(outside)
            min_update = lead if min_update is None else min(min_update, lead)
        else:
            outside_between += int(outside)
            min_between = lead if min_between is None else min(min_between, lead)
        rows.append(
            {
                "time_s": value,
                "mesh_updated": changed,
                "front_h0": ground["front_h0"],
                "level4_outer_face_h0": ground["level4_outer_face_h0"],
                "lead_face_h0": lead,
                "front_outside_level4_face": outside,
                "cells": len(mesh["centres"]),
            }
        )
    baseline_mesh = load_mesh(os.path.join(ROOT, SOURCE, "1e-05"))
    baseline = sector_report(baseline_mesh, "ground")
    nearest = min(rows, key=lambda row: abs(row["time_s"] - 1.0e-5)) if rows else None
    log_tail = open(os.path.join(case_dir, "log.blastFoam"), encoding="utf-8", errors="replace").read()[-500:]
    return {
        "source": SOURCE,
        "case": DEST,
        "window_s": list(WINDOW),
        "saved_steps_in_window": len(rows),
        "between_update_steps": sum(1 for row in rows if not row["mesh_updated"]),
        "update_steps": sum(1 for row in rows if row["mesh_updated"]),
        "front_outside_on_between_steps": outside_between,
        "front_outside_on_update_steps": outside_update,
        "min_lead_face_h0_between": min_between,
        "min_lead_face_h0_update": min_update,
        "nearest_10us": nearest,
        "baseline_10us_ground": {
            "front_h0": baseline["front_h0"],
            "level4_outer_face_h0": baseline["level4_outer_face_h0"],
            "lead_face_h0": baseline["lead_face_h0"],
            "cells": len(baseline_mesh["centres"]),
        },
        "log_has_end": "End" in log_tail,
        "log_has_fatal": "FOAM FATAL" in open(
            os.path.join(case_dir, "log.blastFoam"), encoding="utf-8", errors="replace"
        ).read(),
        "steps": rows,
    }


def main() -> int:
    dest = os.path.join(ROOT, DEST)
    report = {}
    if not os.path.isdir(dest):
        report["prepare"] = prepare()
    if not _finished(dest):
        report["solve"] = solve()
    if not _finished(dest):
        report["ok"] = False
        with open(REPORT, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print(json.dumps(report, indent=2))
        return 1
    report["measure"] = measure()
    measure_body = report["measure"]
    nearest = measure_body.get("nearest_10us") or {}
    baseline = measure_body["baseline_10us_ground"]
    same_solution = (
        nearest
        and abs(nearest["front_h0"] - baseline["front_h0"]) <= 0.05
        and abs(nearest["cells"] - baseline["cells"]) <= max(400, int(0.05 * baseline["cells"]))
    )
    report["same_solution_near_10us"] = same_solution
    report["ok"] = bool(
        measure_body["log_has_end"]
        and not measure_body["log_has_fatal"]
        and measure_body["between_update_steps"] > 0
        and same_solution
    )
    with open(REPORT, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    summary = {key: value for key, value in report.items() if key != "measure"}
    summary["measure"] = {key: value for key, value in measure_body.items() if key != "steps"}
    print(json.dumps(summary, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
