"""Where the front sits between mesh updates, on the level-4 hemisphere.

blastFoam calls refineMesh, then advances time, then writes that time.
A "Refined from" or "Unrefined from" line therefore belongs to the next
"Time =" line, which is the mesh runTime.write() saves. The previous parser
attached the line to the time before it.

A later cell count is a check on that ordering. An unchanged count is not
evidence that the refiner was idle: refine and unrefine can return to the
same count. mesh.update() in this solver returns false and does not refine.

The case is a copy of hemi_ref_L4. endTime is 12 µs and fields are written
every step. hemi_ref_L4 itself is not modified. This is one charge and the
8 to 12 µs window.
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
SECTORS = ("ground", "axis", "mid")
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


def _endpoints(lines):
    def pair(text):
        parts = text.split()
        return int(parts[2]), int(parts[4])

    start, _end = pair(lines[0])
    _start, end = pair(lines[-1])
    return start, end


def parse_solved_steps(log_text: str) -> dict:
    """Attach each refiner message to the time written after it.

    refineMesh runs before runTime++ and before runTime.write(). The cells
    saved at "Time = t" are the cells the message just reported.
    """
    steps = []
    pending = False
    pending_lines = []
    for raw in log_text.splitlines():
        line = raw.strip()
        if line.startswith("Time ="):
            steps.append(
                {
                    "time_s": float(line.split("=", 1)[1]),
                    "mesh_updated": pending,
                    "update_lines": list(pending_lines),
                }
            )
            pending = False
            pending_lines = []
        elif line.startswith("Refined from ") or line.startswith("Unrefined from "):
            pending = True
            pending_lines.append(line)
    return {
        "steps": steps,
        "trailing_update": pending,
        "log_has_end": "\nEnd\n" in log_text or log_text.rstrip().endswith("End"),
        "log_has_fatal": "FOAM FATAL" in log_text,
    }


def _match_step(steps, time_value):
    for step in steps:
        if step["time_s"] == time_value:
            return step
    nearest = None
    for step in steps:
        err = abs(step["time_s"] - time_value)
        if nearest is None or err < nearest[0]:
            nearest = (err, step)
    if nearest is not None and nearest[0] <= 1.0e-15:
        return nearest[1]
    return None


def cell_count_cross_check(rows) -> dict:
    """A new cell count must sit on the updated written time.

    The same count can still be an update. That case is recorded and does
    not fail this check.
    """
    violations = []
    same_count_updates = []
    changes = 0
    for prev, row in zip(rows, rows[1:]):
        if row["cells"] != prev["cells"]:
            changes += 1
            if not row["mesh_updated"]:
                violations.append(
                    {
                        "time_s": row["time_s"],
                        "previous_cells": prev["cells"],
                        "cells": row["cells"],
                    }
                )
        elif row["mesh_updated"]:
            same_count_updates.append(row["time_s"])
    logged = []
    for row in rows:
        if not row["mesh_updated"]:
            continue
        lines = row.get("update_lines") or []
        if not lines:
            logged.append({"time_s": row["time_s"], "reason": "update flag without a refiner line"})
            continue
        _start, end = _endpoints(lines)
        if end != row["cells"]:
            logged.append(
                {
                    "time_s": row["time_s"],
                    "logged_cells": end,
                    "written_cells": row["cells"],
                }
            )
    return {
        "cell_count_changes": changes,
        "changes_without_update_tag": violations,
        "updates_with_unchanged_count": same_count_updates,
        "logged_count_mismatches": logged,
        "ok": not violations and not logged,
    }


def coverage_result(measure: dict) -> dict:
    """Separate a finished analysis from the front-coverage criterion."""
    sectors = measure.get("sectors") or {}
    outside_between = sum(item.get("outside_between", 0) for item in sectors.values())
    outside_update = sum(item.get("outside_update", 0) for item in sectors.values())
    evidence = bool(
        measure.get("log_has_end")
        and not measure.get("log_has_fatal")
        and not measure.get("trailing_update")
        and not measure.get("unmatched_times")
        and measure.get("cross_check", {}).get("ok")
        and set(sectors) == set(SECTORS)
        and all(item.get("between", 0) > 0 and item.get("steps", 0) > 0 for item in sectors.values())
    )
    violation = outside_between > 0 or outside_update > 0
    return {
        "analysis_complete": bool(measure.get("saved_steps_in_window")),
        "evidence_sufficient": evidence,
        "coverage_violation": violation,
        "outside_between": outside_between,
        "outside_update": outside_update,
        "criterion_passed": bool(evidence and not violation),
    }


def _sector_fields(report) -> dict:
    return {
        "front_h0": report["front_h0"],
        "level4_outer_face_h0": report["level4_outer_face_h0"],
        "lead_face_h0": report["lead_face_h0"],
        "front_outside_level4_face": report["front_outside_level4_face"],
    }


def measure(case_dir: str | None = None) -> dict:
    case_dir = case_dir or os.path.join(ROOT, DEST)
    log_path = os.path.join(case_dir, "log.blastFoam")
    parsed = parse_solved_steps(open(log_path, encoding="utf-8", errors="replace").read())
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
    unmatched = []
    sector_summary = {
        kind: {
            "steps": 0,
            "between": 0,
            "update_steps": 0,
            "outside_between": 0,
            "outside_update": 0,
            "min_lead_between": None,
            "min_lead_update": None,
        }
        for kind in SECTORS
    }
    for value, name in names:
        step = _match_step(parsed["steps"], value)
        if step is None:
            unmatched.append(value)
            continue
        mesh = load_mesh(os.path.join(case_dir, name))
        sectors = {kind: _sector_fields(sector_report(mesh, kind)) for kind in SECTORS}
        changed = step["mesh_updated"]
        for kind, fields in sectors.items():
            slot = sector_summary[kind]
            slot["steps"] += 1
            lead = fields["lead_face_h0"]
            outside = fields["front_outside_level4_face"]
            if changed:
                slot["update_steps"] += 1
                slot["outside_update"] += int(outside)
                slot["min_lead_update"] = lead if slot["min_lead_update"] is None else min(slot["min_lead_update"], lead)
            else:
                slot["between"] += 1
                slot["outside_between"] += int(outside)
                slot["min_lead_between"] = lead if slot["min_lead_between"] is None else min(slot["min_lead_between"], lead)
        rows.append(
            {
                "time_s": value,
                "mesh_updated": changed,
                "update_lines": step["update_lines"],
                "cells": len(mesh["centres"]),
                "sectors": sectors,
            }
        )
    baseline_mesh = load_mesh(os.path.join(ROOT, SOURCE, "1e-05"))
    baseline = {kind: _sector_fields(sector_report(baseline_mesh, kind)) for kind in SECTORS}
    baseline["cells"] = len(baseline_mesh["centres"])
    nearest = min(rows, key=lambda row: abs(row["time_s"] - 1.0e-5)) if rows else None
    cross = cell_count_cross_check(rows)
    body = {
        "source": SOURCE,
        "case": os.path.basename(case_dir),
        "ordering": (
            "refineMesh, then Time =, then write. "
            "mesh_updated marks the written time that follows the refiner line."
        ),
        "window_s": list(WINDOW),
        "saved_steps_in_window": len(rows),
        "between_update_steps": sum(1 for row in rows if not row["mesh_updated"]),
        "update_steps": sum(1 for row in rows if row["mesh_updated"]),
        "unmatched_times": unmatched,
        "trailing_update": parsed["trailing_update"],
        "log_has_end": parsed["log_has_end"],
        "log_has_fatal": parsed["log_has_fatal"],
        "cross_check": cross,
        "sectors": sector_summary,
        "nearest_10us": None
        if nearest is None
        else {
            "time_s": nearest["time_s"],
            "mesh_updated": nearest["mesh_updated"],
            "cells": nearest["cells"],
            "sectors": nearest["sectors"],
        },
        "baseline_10us": baseline,
        "steps": rows,
    }
    if nearest is not None:
        ground = nearest["sectors"]["ground"]
        base_ground = baseline["ground"]
        body["provenance_ground_matches_baseline"] = (
            abs(ground["front_h0"] - base_ground["front_h0"]) <= 0.02
            and abs(ground["level4_outer_face_h0"] - base_ground["level4_outer_face_h0"]) <= 0.02
        )
    else:
        body["provenance_ground_matches_baseline"] = False
    body["coverage"] = coverage_result(body)
    return body


def _argument(flag: str) -> str | None:
    if flag not in sys.argv:
        return None
    index = sys.argv.index(flag)
    if index + 1 >= len(sys.argv):
        raise SystemExit(f"{flag} needs a path")
    return sys.argv[index + 1]


def main() -> int:
    dest = os.path.join(ROOT, DEST)
    report_path = _argument("--report") or REPORT
    measure_only = "--measure-only" in sys.argv
    report = {}
    if not measure_only and not os.path.isdir(dest):
        report["prepare"] = prepare()
    if not measure_only and not _finished(dest):
        report["solve"] = solve()
    if not _finished(dest):
        report["ok"] = False
        report["criterion_passed"] = False
        report["evidence_sufficient"] = False
        with open(report_path, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
        print(json.dumps(report, indent=2))
        return 1
    report["measure"] = measure(dest)
    coverage = report["measure"]["coverage"]
    report["analysis_complete"] = coverage["analysis_complete"]
    report["evidence_sufficient"] = coverage["evidence_sufficient"]
    report["coverage_violation"] = coverage["coverage_violation"]
    report["criterion_passed"] = bool(
        coverage["criterion_passed"] and report["measure"]["provenance_ground_matches_baseline"]
    )
    report["ok"] = report["criterion_passed"]
    with open(report_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    summary = {key: value for key, value in report.items() if key != "measure"}
    summary["measure"] = {
        key: value for key, value in report["measure"].items() if key != "steps"
    }
    print(json.dumps(summary, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
