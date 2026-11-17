"""Tail Mass B 10 kg log."""
from __future__ import annotations

import os
import re

LOG = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "phase_d",
    "mass",
    "series_b",
    "tnt_10kg_ig_B",
    "log.blastFoam",
)
END_TIME = 0.025853216280382608


def main() -> None:
    if not os.path.isfile(LOG):
        print("NO_LOG")
        return
    size = os.path.getsize(LOG)
    with open(LOG, "rb") as handle:
        handle.seek(max(0, size - 25000))
        text = handle.read().decode("utf-8", errors="replace")
    times = re.findall(r"(?m)^Time = ([0-9eE+.\-]+)", text)
    clocks = re.findall(r"ClockTime = ([0-9]+) s", text)
    dts = re.findall(r"(?m)^deltaT = ([0-9eE+.\-]+)", text)
    ps = re.findall(r"max\(p\): ([0-9eE+.\-]+)", text)
    ts = re.findall(r"max\(T\): ([0-9eE+.\-]+)", text)
    t = float(times[-1]) if times else None
    clock = clocks[-1] if clocks else "?"
    print(f"size_mb={size/1e6:.1f}")
    print(f"Time={t}")
    print(f"frac={None if t is None else t/END_TIME:.4f}")
    print(f"ClockTime_s={clock}")
    print(f"deltaT={dts[-1] if dts else '?'}")
    print(f"max_p={ps[-1] if ps else '?'}")
    print(f"max_T={ts[-1] if ts else '?'}")
    print(f"fatal={'FOAM FATAL' in text}")
    if t and clock and t > 0:
        print(f"eta_s={(END_TIME / t - 1.0) * float(clock):.0f}")


if __name__ == "__main__":
    main()
