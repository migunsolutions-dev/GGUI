"""Front position and refinement extent at one saved time."""
from __future__ import annotations

import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stage2_hemi_mesh_times import CHARGE_R, H0, P_MARK, _labels, _scalars, centres

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"


def main() -> None:
    case, time_name = sys.argv[1], sys.argv[2]
    time_dir = os.path.join(ROOT, case, time_name)
    level = _labels(os.path.join(time_dir, "polyMesh", "cellLevel"))
    pressure = _scalars(os.path.join(time_dir, "p"))
    xyz = centres(time_dir)
    front = 0.0
    farthest = {}
    counts = {}
    for (x, y, z), lv, p in zip(xyz, level, pressure):
        radius = math.hypot(x, z)
        dist = math.hypot(radius, y)
        counts[lv] = counts.get(lv, 0) + 1
        farthest[lv] = max(farthest.get(lv, 0.0), dist)
        if y < H0 and p > P_MARK:
            front = max(front, radius)
        if radius < H0 and p > P_MARK:
            front = max(front, y)
    fine = farthest.get(4, 0.0)
    print(json.dumps({
        "case": case,
        "time": time_name,
        "cells": len(level),
        "levels": {str(k): counts[k] for k in sorted(counts)},
        "front_h0": front / H0,
        "level4_extent_h0": fine / H0,
        "lead_h0": (fine - front) / H0,
        "charge_radius_h0": CHARGE_R / H0,
    }, indent=2))


if __name__ == "__main__":
    main()
