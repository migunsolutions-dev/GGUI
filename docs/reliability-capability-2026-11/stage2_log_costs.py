"""Summarize saved blastFoam logs: AMR events, zero minima, and step cost."""
from __future__ import annotations

import json
import os
import re

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
LOGS = ("hemi_ref_L4", "hemi_ref_L4_inspect")
MARKS = (1e-5, 2e-5, 3e-5, 4e-5, 7e-5, 1e-4)


def summarize(name: str) -> dict:
    path = os.path.join(ROOT, name, "log.blastFoam")
    time = None
    clock = None
    cpu = None
    cells = None
    first_zero_p = None
    first_zero_t = None
    last = {}
    marks = {}
    events = []
    step_cpu = []
    previous_cpu = 0.0
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            refined = re.search(r"(Refined|Unrefined) from (\d+) to (\d+) cells", line)
            if refined and time is not None:
                cells = int(refined.group(3))
                events.append({
                    "time_s": time,
                    "action": refined.group(1).lower(),
                    "from": int(refined.group(2)),
                    "to": cells,
                })
                continue
            timed = re.match(r"Time = ([0-9.eE+-]+)", line)
            if timed:
                time = float(timed.group(1))
                continue
            limits = re.search(
                r"min\(p\): ([0-9.eE+-]+).*|max\(p\): ([0-9.eE+-]+), min\(p\): ([0-9.eE+-]+)",
                line,
            )
            if "min(p):" in line:
                parts = line.replace(",", " ").split()
                try:
                    p_index = parts.index("min(p):")
                    t_line = None
                    minimum_p = float(parts[p_index + 1])
                except (ValueError, IndexError):
                    minimum_p = None
                else:
                    if minimum_p == 0.0 and first_zero_p is None:
                        first_zero_p = time
                    last["min_p"] = minimum_p
                    last["time_s"] = time
                continue
            if "min(T):" in line:
                parts = line.replace(",", " ").split()
                try:
                    minimum_t = float(parts[parts.index("min(T):") + 1])
                except (ValueError, IndexError):
                    continue
                if minimum_t == 0.0 and first_zero_t is None:
                    first_zero_t = time
                last["min_T"] = minimum_t
                continue
            clocks = re.search(
                r"ExecutionTime = ([0-9.eE+-]+) s\s+ClockTime = ([0-9.eE+-]+) s",
                line,
            )
            if clocks and time is not None:
                cpu = float(clocks.group(1))
                clock = float(clocks.group(2))
                step_cpu.append(cpu - previous_cpu)
                previous_cpu = cpu
                for mark in MARKS:
                    key = f"{mark:.0e}"
                    if key not in marks and time + 1e-12 >= mark:
                        marks[key] = {
                            "time_s": time,
                            "clock_s": clock,
                            "cpu_s": cpu,
                            "cells": cells,
                            "min_p": last.get("min_p"),
                            "min_T": last.get("min_T"),
                        }
    positive = [value for value in step_cpu if value > 0]
    return {
        "case": name,
        "events": len(events),
        "first_events": events[:8],
        "last_events": events[-6:],
        "first_zero_p_s": first_zero_p,
        "first_zero_T_s": first_zero_t,
        "final": {"time_s": time, "clock_s": clock, "cpu_s": cpu, "cells": cells, **last},
        "marks": marks,
        "steps": len(positive),
        "median_step_cpu_s": sorted(positive)[len(positive) // 2] if positive else None,
        "max_step_cpu_s": max(positive) if positive else None,
    }


def main() -> None:
    print(json.dumps([summarize(name) for name in LOGS], indent=2))


if __name__ == "__main__":
    main()
