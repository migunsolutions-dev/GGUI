"""Front, transition shells, charge levels, and conserved mass at saved times."""
from __future__ import annotations

import json
import math
import os
import re
import sys

CHARGE_R = 0.06641271894185598
H0 = 2.0 * CHARGE_R / 10.0
P_MARK = 1.5 * 101325.0
ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"


def _after(text: str) -> str:
    match = re.search(r"\n\d+\s*\n\(", text)
    if match is None:
        raise RuntimeError("no list")
    return text[match.end():]


def _scalars(path: str):
    if not os.path.isfile(path):
        return None
    text = open(path, encoding="utf-8", errors="replace").read()
    start = re.search(r"internalField\s+nonuniform\s+List<scalar>\s+\d+", text)
    if start is None:
        uniform = re.search(r"internalField\s+uniform\s+([^;]+);", text)
        if uniform is None:
            return None
        return [float(uniform.group(1).split()[0])]
    values = []
    for line in text[start.end():].splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(float(stripped))
    return values


def _labels(path: str):
    values = []
    for line in _after(open(path, encoding="utf-8", errors="replace").read()).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(int(stripped))
    return values


def _points(path: str):
    pts = []
    for line in _after(open(path, encoding="utf-8", errors="replace").read()).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped.startswith("("):
            pts.append(tuple(float(part) for part in stripped.strip("()").split()))
    return pts


def _faces(path: str):
    faces = []
    for line in _after(open(path, encoding="utf-8", errors="replace").read()).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if "(" in stripped:
            inside = stripped[stripped.index("(") + 1:stripped.rindex(")")]
            faces.append([int(part) for part in inside.split()])
    return faces


def analyze(case: str, time_name: str) -> dict:
    time_dir = os.path.join(ROOT, case, time_name)
    points = _points(os.path.join(time_dir, "polyMesh", "points"))
    faces = _faces(os.path.join(time_dir, "polyMesh", "faces"))
    owner = _labels(os.path.join(time_dir, "polyMesh", "owner"))
    neighbour_path = os.path.join(time_dir, "polyMesh", "neighbour")
    neighbour = _labels(neighbour_path) if os.path.isfile(neighbour_path) else []
    level = _labels(os.path.join(time_dir, "polyMesh", "cellLevel"))
    pressure = _scalars(os.path.join(time_dir, "p"))
    if pressure is not None and len(pressure) == 1:
        pressure = pressure * len(level)
    if pressure is None or len(pressure) != len(level):
        raise RuntimeError(f"{case} {time_name}: p={None if pressure is None else len(pressure)} cells={len(level)}")
    alpha = _scalars(os.path.join(time_dir, "alpha.c4"))
    rho_phase = _scalars(os.path.join(time_dir, "rho.c4"))
    rho_e = _scalars(os.path.join(time_dir, "rhoE"))
    n_cells = len(level)
    n_internal = len(neighbour)
    acc = [[0.0, 0.0, 0.0, 0] for _ in range(n_cells)]
    volume = [0.0] * n_cells
    areas = []
    for face in faces:
        sx = sy = sz = cx = cy = cz = 0.0
        count = len(face)
        for index, point in enumerate(face):
            x, y, z = points[point]
            nx, ny, nz = points[face[(index + 1) % count]]
            sx += (y - ny) * (z + nz)
            sy += (z - nz) * (x + nx)
            sz += (x - nx) * (y + ny)
            cx += x
            cy += y
            cz += z
        areas.append((0.5 * sx, 0.5 * sy, 0.5 * sz, cx / count, cy / count, cz / count))
    for face_index, (sx, sy, sz, cx, cy, cz) in enumerate(areas):
        own = owner[face_index]
        slot = acc[own]
        slot[0] += cx
        slot[1] += cy
        slot[2] += cz
        slot[3] += 1
        volume[own] += (sx * cx + sy * cy + sz * cz) / 3.0
        if face_index < n_internal:
            nei = neighbour[face_index]
            slot = acc[nei]
            slot[0] += cx
            slot[1] += cy
            slot[2] += cz
            slot[3] += 1
            volume[nei] -= (sx * cx + sy * cy + sz * cz) / 3.0
    if alpha is not None and len(alpha) == 1:
        alpha = alpha * n_cells
    if rho_phase is not None and len(rho_phase) == 1:
        rho_phase = rho_phase * n_cells
    if rho_e is not None and len(rho_e) == 1:
        rho_e = rho_e * n_cells
    front = 0.0
    counts = {}
    charge_levels = {}
    behind_levels = {}
    ground = []
    explosive = 0.0
    energy = 0.0
    zero_p = 0
    zero_p_dist = None
    for cell, lv in enumerate(level):
        x, y, z = (acc[cell][0] / acc[cell][3], acc[cell][1] / acc[cell][3], acc[cell][2] / acc[cell][3])
        radius = math.hypot(x, z)
        dist = math.hypot(radius, y)
        counts[lv] = counts.get(lv, 0) + 1
        p = pressure[cell]
        if y < H0 and p > P_MARK:
            front = max(front, radius)
        if radius < H0 and p > P_MARK:
            front = max(front, y)
        if p == 0.0:
            zero_p += 1
            zero_p_dist = dist if zero_p_dist is None else min(zero_p_dist, dist)
        if dist < CHARGE_R:
            charge_levels[lv] = charge_levels.get(lv, 0) + 1
        if y < H0:
            ground.append((radius, lv))
        if alpha is not None and rho_phase is not None and volume[cell] > 0.0:
            explosive += alpha[cell] * rho_phase[cell] * volume[cell]
        if rho_e is not None and volume[cell] > 0.0:
            energy += rho_e[cell] * volume[cell]
    behind_cut = front - 2.0 * H0
    if behind_cut > 0.0:
        for cell, lv in enumerate(level):
            x, y, z = (acc[cell][0] / acc[cell][3], acc[cell][1] / acc[cell][3], acc[cell][2] / acc[cell][3])
            if math.hypot(math.hypot(x, z), y) < behind_cut:
                behind_levels[lv] = behind_levels.get(lv, 0) + 1
    r4 = max((radius for radius, lv in ground if lv == 4), default=None)
    r0 = None
    if r4 is not None:
        outer = [radius for radius, lv in ground if lv == 0 and radius > r4]
        r0 = min(outer) if outer else None
    shells = {}
    if r4 is not None:
        for lv in (1, 2, 3):
            band = [radius for radius, level_value in ground if level_value == lv and radius >= r4 - 0.05 * H0]
            if band:
                shells[str(lv)] = {
                    "inner_h0": (min(band) - r4) / H0,
                    "outer_h0": (max(band) - r4) / H0,
                    "cells": len(band),
                }
    fine = max((math.hypot(math.hypot(acc[c][0] / acc[c][3], acc[c][2] / acc[c][3]), acc[c][1] / acc[c][3]) for c, lv in enumerate(level) if lv == 4), default=0.0)
    return {
        "case": case,
        "time": time_name,
        "cells": n_cells,
        "levels": {str(k): counts[k] for k in sorted(counts)},
        "front_h0": front / H0,
        "level4_extent_h0": fine / H0,
        "lead_h0": (fine - front) / H0,
        "charge_levels": {str(k): charge_levels[k] for k in sorted(charge_levels)},
        "behind_front_levels": {str(k): behind_levels[k] for k in sorted(behind_levels)},
        "outer_transition_h0": None if r4 is None or r0 is None else (r0 - r4) / H0,
        "outer_shells_from_level4": shells,
        "explosive_mass_kg": explosive * 36.0 if alpha is not None else None,
        "total_energy_j": energy * 36.0 if rho_e is not None else None,
        "zero_p_cells": zero_p,
        "zero_p_nearest_h0": None if zero_p_dist is None else zero_p_dist / H0,
    }


def main() -> None:
    jobs = [tuple(item.split(":")) for item in sys.argv[1:]]
    print(json.dumps([analyze(case, time_name) for case, time_name in jobs], indent=2))


if __name__ == "__main__":
    main()
