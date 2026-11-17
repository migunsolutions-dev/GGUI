"""Parse blastFoam log for deltaT / Courant statistics."""
from __future__ import annotations

import json
import re
from pathlib import Path

LOG = Path(
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work"
    r"\TNT20_1D_20261117_131032\log.blastFoam"
)
OUT = Path(r"C:\VIPER_COMPARE\20261117_tnt20_20m\report\jwl_dt_stats.json")

RE_DT = re.compile(r"^deltaT\s*=\s*([0-9.eE+\-]+)")
RE_T = re.compile(r"^Time\s*=\s*([0-9.eE+\-]+)")
RE_CO = re.compile(r"Courant Number Mean/Max =\s*([0-9.eE+\-]+),\s*([0-9.eE+\-]+)")
RE_CLOCK = re.compile(r"ExecutionTime =\s*([0-9.eE+\-]+)\s*s\s+ClockTime =\s*([0-9.eE+\-]+)\s*s")


def main() -> None:
    dts, times, cos, clocks = [], [], [], []
    text = LOG.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        m = RE_DT.match(line.strip())
        if m:
            dts.append(float(m.group(1)))
            continue
        m = RE_T.match(line.strip())
        if m:
            times.append(float(m.group(1)))
            continue
        m = RE_CO.search(line)
        if m:
            cos.append((float(m.group(1)), float(m.group(2))))
            continue
        m = RE_CLOCK.search(line)
        if m:
            clocks.append((float(m.group(1)), float(m.group(2))))
    payload = {
        "n_dt": len(dts),
        "n_time": len(times),
        "t_last": times[-1] if times else None,
        "dt_min": min(dts) if dts else None,
        "dt_max": max(dts) if dts else None,
        "dt_last": dts[-1] if dts else None,
        "co_max_last": cos[-1][1] if cos else None,
        "co_max_peak": max(c[1] for c in cos) if cos else None,
        "clock_s": clocks[-1][1] if clocks else None,
        "exec_s": clocks[-1][0] if clocks else None,
        "steps_per_clock_s": (len(dts) / clocks[-1][1]) if clocks and clocks[-1][1] else None,
        "physical_per_clock": (times[-1] / clocks[-1][1]) if times and clocks and clocks[-1][1] else None,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
