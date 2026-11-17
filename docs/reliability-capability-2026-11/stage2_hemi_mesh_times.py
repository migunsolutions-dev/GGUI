"""Summarize refinement versus the pressure front at written times."""
from __future__ import annotations

import json
import math
import os
import re

CASE = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2\hemi_ref_L4"
CHARGE_R = 0.06641271894185598
H0 = 2.0 * CHARGE_R / 10.0
P_MARK = 1.5 * 101325.0


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _scalars(path: str):
    text = _read(path)
    start = re.search(r"internalField\s+nonuniform\s+List<scalar>\s+(\d+)", text)
    if not start:
        uniform = re.search(r"internalField\s+uniform\s+([^;]+);", text)
        return ("uniform", float(uniform.group(1).split()[0])) if uniform else None
    values = []
    for line in text[start.end():].splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(float(stripped))
    return values


def _labels(path: str):
    text = _read(path)
    start = re.search(r"\n(\d+)\s*\n\(", text)
    if not start:
        return None
    values = []
    for line in text[start.end():].splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(int(stripped))
    return values


def _points(path: str):
    text = _read(path)
    start = re.search(r"\n(\d+)\s*\n\(", text)
    pts = []
    for line in text[start.end():].splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped.startswith("("):
            x, y, z = (float(part) for part in stripped.strip("()").split())
            pts.append((x, y, z))
    return pts


def _faces(path: str):
    text = _read(path)
    start = re.search(r"\n(\d+)\s*\n\(", text)
    faces = []
    for line in text[start.end():].splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if "(" in stripped:
            inside = stripped[stripped.index("(") + 1:stripped.rindex(")")]
            faces.append([int(part) for part in inside.split()])
    return faces


def _owner(path: str):
    return _labels(path)


def centres(time_dir: str):
    pts = _points(os.path.join(time_dir, "polyMesh", "points"))
    faces = _faces(os.path.join(time_dir, "polyMesh", "faces"))
    owner = _owner(os.path.join(time_dir, "polyMesh", "owner"))
    n_cells = max(owner) + 1
    acc = [[0.0, 0.0, 0.0, 0] for _ in range(n_cells)]
    for face, cell in zip(faces, owner):
        sx = sy = sz = 0.0
        for point in face:
            x, y, z = pts[point]
            sx += x
            sy += y
            sz += z
        n = float(len(face))
        slot = acc[cell]
        slot[0] += sx / n
        slot[1] += sy / n
        slot[2] += sz / n
        slot[3] += 1
    # Neighbour faces belong to the neighbour cell as well.
    neighbour_path = os.path.join(time_dir, "polyMesh", "neighbour")
    if os.path.isfile(neighbour_path):
        neighbour = _owner(neighbour_path)
        for face, cell in zip(faces, neighbour):
            if cell < 0:
                continue
            sx = sy = sz = 0.0
            for point in face:
                x, y, z = pts[point]
                sx += x
                sy += y
                sz += z
            n = float(len(face))
            slot = acc[cell]
            slot[0] += sx / n
            slot[1] += sy / n
            slot[2] += sz / n
            slot[3] += 1
    out = []
    for sx, sy, sz, count in acc:
        out.append((sx / count, sy / count, sz / count))
    return out


def summarize(time_name: str) -> dict:
    time_dir = os.path.join(CASE, time_name)
    level = _labels(os.path.join(time_dir, "polyMesh", "cellLevel"))
    pressure = _scalars(os.path.join(time_dir, "p"))
    xyz = centres(time_dir)
    counts = {}
    farthest = {}
    ground_front = 0.0
    axis_front = 0.0
    fine_behind = 0
    coarse_behind = 0
    fine_ahead = 0
    for (x, y, z), lv, p in zip(xyz, level, pressure):
        radius = math.hypot(x, z)
        dist = math.hypot(radius, y)
        counts[lv] = counts.get(lv, 0) + 1
        farthest[lv] = max(farthest.get(lv, 0.0), dist)
        on_ground = y < H0
        on_axis = radius < H0
        if on_ground and p > P_MARK:
            ground_front = max(ground_front, radius)
        if on_axis and p > P_MARK:
            axis_front = max(axis_front, y)
    front = max(ground_front, axis_front)
    for (x, y, z), lv in zip(xyz, level):
        radius = math.hypot(x, z)
        dist = math.hypot(radius, y)
        if dist < front - 0.5 * H0:
            if lv >= 3:
                fine_behind += 1
            if lv == 0:
                coarse_behind += 1
        elif dist > front + 0.25 * H0 and lv >= 3:
            fine_ahead += 1
    return {
        "time": time_name,
        "cells": len(level),
        "levels": {str(k): counts[k] for k in sorted(counts)},
        "farthest_h0": {str(k): farthest[k] / H0 for k in sorted(farthest)},
        "ground_front_m": ground_front,
        "axis_front_m": axis_front,
        "front_h0": front / H0,
        "charge_radius_h0": CHARGE_R / H0,
        "fine_cells_behind_front": fine_behind,
        "coarse_cells_behind_front": coarse_behind,
        "fine_cells_ahead_of_front": fine_ahead,
    }


def main() -> None:
    times = []
    for name in os.listdir(CASE):
        if os.path.isfile(os.path.join(CASE, name, "polyMesh", "cellLevel")) and name != "constant":
            times.append(name)
    def key(name: str) -> float:
        try:
            return float(name)
        except ValueError:
            return -1.0
    chosen = [name for name in sorted(times, key=key) if name != "0"]
    print(json.dumps([summarize(name) for name in chosen], indent=2))


if __name__ == "__main__":
    main()
