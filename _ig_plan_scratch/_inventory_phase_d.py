"""Inventory Phase D blastFoam case completion."""
from __future__ import annotations

import os
import re

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "phase_d")


def main() -> None:
    cases = []
    for root, _dirs, files in os.walk(BASE):
        if "log.blastFoam" in files:
            cases.append(root)
    print("CASE_COUNT", len(cases))
    for case in sorted(cases):
        log = os.path.join(case, "log.blastFoam")
        text = open(log, encoding="utf-8", errors="replace").read()
        ok = bool(re.search(r"^End\s*$", text, flags=re.M))
        fatal = "FOAM FATAL" in text or "Aborted" in text
        times = re.findall(r"^Time\s*=\s*([0-9eE+.\-]+)", text, flags=re.M)
        elapsed = "-"
        wall = os.path.join(case, "log.walltime")
        if os.path.isfile(wall):
            match = re.search(r"ELAPSED_SEC\s+([0-9eE+.\-]+)", open(wall, encoding="utf-8").read())
            if match:
                elapsed = match.group(1)
        status = "OK" if ok else ("FAIL" if fatal else "RUN")
        last_t = times[-1] if times else "-"
        rel = os.path.relpath(case, BASE)
        print(f"{status:4} t={last_t:16} wall={elapsed:12} {rel}")


if __name__ == "__main__":
    main()
