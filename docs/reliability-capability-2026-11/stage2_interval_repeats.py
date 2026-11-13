"""Six fresh interval comparisons, interleaved 3, 12, 12, 3, 3, 12.

New directories only. Refuses a name that already has a solver log.
Does not touch the preserved Stage 2 cases.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stage2_controlled import ROOT, _counts, build
from generator_2d import Generator2D
from wsl_runtime import run_wsl_command

# Shared by every repeat. The interval is the only change.
COMMON = {
    "end_time_s": 4.0e-5,
    "write_interval_time": 1.0e-5,
    "timeout_s": 2400,
}
ORDER = (
    ("hemi_ivrep_3_a", 3),
    ("hemi_ivrep_12_a", 12),
    ("hemi_ivrep_12_b", 12),
    ("hemi_ivrep_3_b", 3),
    ("hemi_ivrep_3_c", 3),
    ("hemi_ivrep_12_c", 12),
)


def _log_times(case: str) -> dict:
    path = os.path.join(case, "log.blastFoam")
    text = open(path, encoding="utf-8", errors="replace").read()
    clocks = re.findall(r"ExecutionTime = ([0-9.eE+-]+) s\s+ClockTime = ([0-9.eE+-]+) s", text)
    if not clocks:
        return {}
    execution, clock = clocks[-1]
    peaks = [int(value) for value in re.findall(r"(?:Refined|Unrefined) from \d+ to (\d+)", text)]
    return {
        "solve_cpu_s": float(execution),
        "solve_clock_s": float(clock),
        "peak_cells": max(peaks) if peaks else None,
    }


def run_one(name: str, interval: int) -> dict:
    spec = dict(COMMON)
    timeout_s = float(spec.pop("timeout_s"))
    spec["refine_interval"] = interval
    spec["unrefine_interval"] = interval
    case, inputs, _charge = build(name, **spec)
    dynamic = open(os.path.join(case, "constant", "dynamicMeshDict"), encoding="utf-8").read()
    report = {
        "name": name,
        "interval": interval,
        "case": case,
        "end_time_s": inputs.end_time_s,
        "write_interval_time": inputs.write_interval_time,
        "begin_unrefine": inputs.begin_unrefine,
        "refine_interval_written": f"refineInterval{interval};" in dynamic.replace(" ", ""),
        "unrefine_interval_written": f"unrefineInterval{interval};" in dynamic.replace(" ", ""),
        "balance_off": "balanceno;" in dynamic.replace(" ", ""),
    }
    command = Generator2D(ROOT).initialization_command(inputs)
    started = time.perf_counter()
    init = run_wsl_command(case, command + " && postProcess -func writeCellVolumes", timeout_s=900)
    report["init_wall_s"] = round(time.perf_counter() - started, 2)
    report["init_ok"] = init.ok
    report["init_exit"] = init.exit_code
    if not init.ok:
        report["tail"] = ((init.stdout or "") + (init.stderr or ""))[-1500:]
        return report
    report["after_init"] = _counts(case)
    started = time.perf_counter()
    solve = run_wsl_command(case, "blastFoam > log.blastFoam 2>&1", timeout_s=timeout_s)
    report["host_wall_s"] = round(time.perf_counter() - started, 2)
    report["solve_ok"] = solve.ok
    report["solve_exit"] = solve.exit_code
    report.update(_log_times(case))
    report["times"] = _counts(case)
    if not solve.ok:
        report["solve_tail"] = ((solve.stdout or "") + (solve.stderr or ""))[-1500:]
    return report


def main() -> int:
    rows = []
    for name, interval in ORDER:
        print("START", name, interval, flush=True)
        row = run_one(name, interval)
        rows.append(row)
        print("DONE", json.dumps({k: row[k] for k in row if k != "times"}), flush=True)
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage2_interval_repeats.json")
        with open(out, "w", encoding="utf-8") as handle:
            json.dump(rows, handle, indent=2)
        if not row.get("solve_ok"):
            print("STOP_AFTER_FAILURE", name, flush=True)
            return 1
    print("ALL_INTERVAL_REPEATS_DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
