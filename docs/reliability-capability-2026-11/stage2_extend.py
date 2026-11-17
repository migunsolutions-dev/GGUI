"""Continue a finished case from its latest time. Does not delete saved times."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from wsl_runtime import run_wsl_command

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"


def latest_time(case: str) -> str:
    best_value = -1.0
    best_name = None
    for name in os.listdir(case):
        if not os.path.isdir(os.path.join(case, name, "polyMesh")):
            continue
        try:
            value = float(name)
        except ValueError:
            continue
        if value >= best_value:
            best_value = value
            best_name = name
    if best_name is None:
        raise SystemExit(f"no time mesh in {case}")
    return best_name


def patch_control(path: str, end_time: float) -> dict:
    text = open(path, encoding="utf-8").read()
    if "stopAt endTime;" not in text and "stopAt          endTime;" not in text:
        raise SystemExit(f"stopAt is not endTime in {path}")
    original = text
    text = re.sub(r"startFrom\s+[^;]+;", "startFrom latestTime;", text, count=1)
    text = re.sub(
        r"endTime\s+[^;]+;",
        f"endTime {end_time:.12g};",
        text,
        count=1,
    )
    if text == original:
        raise SystemExit("controlDict did not change")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return {"startFrom": "latestTime", "endTime": end_time}


def main() -> int:
    name, end_time = sys.argv[1], float(sys.argv[2])
    case = os.path.join(ROOT, name)
    before = latest_time(case)
    log_path = os.path.join(case, "log.blastFoam")
    if os.path.isfile(log_path):
        shutil.copy2(log_path, os.path.join(case, f"log.blastFoam.before_{before}"))
    control = patch_control(os.path.join(case, "system", "controlDict"), end_time)
    started = time.perf_counter()
    result = run_wsl_command(
        case,
        "blastFoam > log.blastFoam.extend 2>&1",
        timeout_s=2400,
    )
    report = {
        "case": case,
        "resumed_from": before,
        "control": control,
        "solve_ok": result.ok,
        "solve_exit": result.exit_code,
        "solve_wall_s": round(time.perf_counter() - started, 2),
        "latest_after": latest_time(case),
    }
    if not result.ok:
        report["tail"] = ((result.stdout or "") + (result.stderr or ""))[-1500:]
    print(json.dumps(report, indent=2))
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
