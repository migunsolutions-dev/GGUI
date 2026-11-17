"""Tail Phase D Far log without reading the whole file."""
from __future__ import annotations

import os
import re

LOG = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "phase_d",
    "matrix",
    "far",
    "tnt_1kg_ig_far",
    "log.blastFoam",
)
END_TIME = 0.1


def tail_text(path: str, nbytes: int = 20000) -> str:
    size = os.path.getsize(path)
    with open(path, "rb") as handle:
        handle.seek(max(0, size - nbytes))
        return handle.read().decode("utf-8", errors="replace")


def main() -> None:
    if not os.path.isfile(LOG):
        print("NO_LOG")
        return
    text = tail_text(LOG)
    times = re.findall(r"(?m)^Time = ([0-9eE+.\-]+)", text)
    clocks = re.findall(r"ClockTime = ([0-9]+) s", text)
    dts = re.findall(r"(?m)^deltaT = ([0-9eE+.\-]+)", text)
    ps = re.findall(r"max\(p\): ([0-9eE+.\-]+)", text)
    ts = re.findall(r"max\(T\): ([0-9eE+.\-]+)", text)
    fatal = "FOAM FATAL" in text
    t = float(times[-1]) if times else None
    clock = clocks[-1] if clocks else "?"
    print(f"size_mb={os.path.getsize(LOG)/1e6:.1f}")
    print(f"Time={t}")
    print(f"frac={None if t is None else t/END_TIME:.4f}")
    print(f"ClockTime_s={clock}")
    print(f"deltaT={dts[-1] if dts else '?'}")
    print(f"max_p={ps[-1] if ps else '?'}")
    print(f"max_T={ts[-1] if ts else '?'}")
    print(f"fatal={fatal}")
    if t and clock and t > 0:
        eta = (END_TIME / t - 1.0) * float(clock)
        print(f"eta_s={eta:.0f}")


if __name__ == "__main__":
    main()
