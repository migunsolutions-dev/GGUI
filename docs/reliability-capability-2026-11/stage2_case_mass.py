"""Represented mass and charge-cell levels for a saved time. Read only."""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"


def _list(path: str, kind: str):
    text = open(path, encoding="utf-8", errors="replace").read()
    if kind == "scalar":
        start = re.search(r"internalField\s+nonuniform\s+List<scalar>\s+\d+", text)
        if start is None:
            uniform = re.search(r"internalField\s+uniform\s+([^;]+);", text)
            return [float(uniform.group(1).split()[0])]
        body = text[start.end():]
    else:
        body = text[re.search(r"\n\d+\s*\n\(", text).end():]
    values = []
    caster = float if kind == "scalar" else int
    for line in body.splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(caster(stripped))
    return values


def main() -> None:
    case, time_name = sys.argv[1], sys.argv[2]
    folder = os.path.join(ROOT, case, time_name)
    alpha = _list(os.path.join(folder, "alpha.c4"), "scalar")
    rho = _list(os.path.join(folder, "rho.c4"), "scalar")
    volume_path = os.path.join(folder, "V")
    volume = _list(volume_path, "scalar") if os.path.isfile(volume_path) else None
    level = _list(os.path.join(folder, "polyMesh", "cellLevel"), "label")
    n_cells = len(level)
    if len(alpha) == 1:
        alpha = alpha * n_cells
    if len(rho) == 1:
        rho = rho * n_cells
    if volume is not None and len(volume) == 1:
        volume = volume * n_cells
    sector = 0.0
    charge_levels = {}
    densities = []
    for index, lv in enumerate(level):
        if alpha[index] <= 0.5:
            continue
        densities.append(rho[index])
        charge_levels[str(lv)] = charge_levels.get(str(lv), 0) + 1
        if volume is not None:
            sector += alpha[index] * rho[index] * volume[index]
    print(json.dumps({
        "case": case,
        "time": time_name,
        "cells": n_cells,
        "charge_cells": sum(charge_levels.values()),
        "charge_levels": charge_levels,
        "density_min": min(densities) if densities else None,
        "density_max": max(densities) if densities else None,
        "represented_mass_kg": (sector * 36.0) if volume is not None else None,
    }, indent=2))


if __name__ == "__main__":
    main()
