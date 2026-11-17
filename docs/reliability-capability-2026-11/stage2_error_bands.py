"""Estimate the installed densityGradient indicator on saved Stage 2 meshes.

The estimator is the one in blastFoam densityGradient.C: a dimensionless
curvature residual, then errorEstimator::normalize. This script reports the
residual before that normalization so a threshold change has a measured
direction. It does not modify the cases.
"""
from __future__ import annotations

import json
import math
import os
import re

CHARGE_R = 0.06641271894185598
H0 = 2.0 * CHARGE_R / 10.0
P_MARK = 1.5 * 101325.0
ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
CASES = {
    "hemi_ref_L4": ("1e-05", "2e-05", "4e-05", "7e-05", "0.0001"),
    "hemi_ref_L4_inspect": ("1e-05", "4e-05", "4.107363455e-05"),
}


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _after_count(text: str) -> str:
    match = re.search(r"\n\d+\s*\n\(", text)
    if match is None:
        raise RuntimeError("no counted list")
    return text[match.end():]


def _scalars(path: str):
    text = _read(path)
    start = re.search(r"internalField\s+nonuniform\s+List<scalar>\s+(\d+)", text)
    if start is None:
        uniform = re.search(r"internalField\s+uniform\s+([^;]+);", text)
        if uniform is None:
            raise RuntimeError(path)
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
    for line in _after_count(_read(path)).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(int(stripped))
    return values


def _points(path: str):
    pts = []
    for line in _after_count(_read(path)).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped.startswith("("):
            x, y, z = (float(part) for part in stripped.strip("()").split())
            pts.append((x, y, z))
    return pts


def _faces(path: str):
    faces = []
    for line in _after_count(_read(path)).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if "(" in stripped:
            inside = stripped[stripped.index("(") + 1:stripped.rindex(")")]
            faces.append([int(part) for part in inside.split()])
    return faces


def _percentile(values, fraction: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(fraction * (len(ordered) - 1)))))
    return ordered[index]


def _stats(values):
    if not values:
        return {"n": 0}
    above = sum(1 for value in values if value > 0.1)
    below = sum(1 for value in values if value < 0.1)
    return {
        "n": len(values),
        "p50": _percentile(values, 0.50),
        "p90": _percentile(values, 0.90),
        "p99": _percentile(values, 0.99),
        "max": max(values),
        "fraction_above_0p1": above / len(values),
        "fraction_below_0p1": below / len(values),
    }


def analyze(case: str, time_name: str) -> dict:
    time_dir = os.path.join(ROOT, case, time_name)
    points = _points(os.path.join(time_dir, "polyMesh", "points"))
    faces = _faces(os.path.join(time_dir, "polyMesh", "faces"))
    owner = _labels(os.path.join(time_dir, "polyMesh", "owner"))
    neighbour = _labels(os.path.join(time_dir, "polyMesh", "neighbour"))
    level = _labels(os.path.join(time_dir, "polyMesh", "cellLevel"))
    rho = _scalars(os.path.join(time_dir, "rho"))
    pressure = _scalars(os.path.join(time_dir, "p"))
    temperature = _scalars(os.path.join(time_dir, "T"))
    n_cells = len(level)
    n_internal = len(neighbour)
    centres = [[0.0, 0.0, 0.0, 0] for _ in range(n_cells)]
    areas = []
    for face in faces:
        sx = sy = sz = 0.0
        cx = cy = cz = 0.0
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
        slot = centres[owner[len(areas) - 1]]
        slot[0] += cx / count
        slot[1] += cy / count
        slot[2] += cz / count
        slot[3] += 1
    for face_index, cell in enumerate(neighbour):
        cx, cy, cz = areas[face_index][3:]
        slot = centres[cell]
        slot[0] += cx
        slot[1] += cy
        slot[2] += cz
        slot[3] += 1
    xyz = [(slot[0] / slot[3], slot[1] / slot[3], slot[2] / slot[3]) for slot in centres]
    volume = [0.0] * n_cells
    grad = [[0.0, 0.0, 0.0] for _ in range(n_cells)]
    for face_index, (sx, sy, sz, cx, cy, cz) in enumerate(areas):
        own = owner[face_index]
        flux = sx * cx + sy * cy + sz * cz
        volume[own] += flux / 3.0
        if face_index < n_internal:
            nei = neighbour[face_index]
            volume[nei] -= flux / 3.0
            rho_face = 0.5 * (rho[own] + rho[nei])
            grad[own][0] += rho_face * sx
            grad[own][1] += rho_face * sy
            grad[own][2] += rho_face * sz
            grad[nei][0] -= rho_face * sx
            grad[nei][1] -= rho_face * sy
            grad[nei][2] -= rho_face * sz
        else:
            grad[own][0] += rho[own] * sx
            grad[own][1] += rho[own] * sy
            grad[own][2] += rho[own] * sz
    for cell in range(n_cells):
        scale = 1.0 / volume[cell] if volume[cell] > 0.0 else 0.0
        grad[cell][0] *= scale
        grad[cell][1] *= scale
        grad[cell][2] *= scale
    error = [0.0] * n_cells
    for face_index in range(n_internal):
        own = owner[face_index]
        nei = neighbour[face_index]
        dx = xyz[nei][0] - xyz[own][0]
        dy = xyz[nei][1] - xyz[own][1]
        dz = xyz[nei][2] - xyz[own][2]
        magdr = math.sqrt(dx * dx + dy * dy + dz * dz)
        if magdr <= 0.0:
            continue
        slope = (rho[nei] - rho[own]) / magdr
        rho_face = 0.5 * (rho[nei] + rho[own])
        length = 0.5 * (volume[own] ** (1.0 / 3.0) + volume[nei] ** (1.0 / 3.0))
        floor = 0.3 * rho_face / length
        own_dot = (grad[own][0] * dx + grad[own][1] * dy + grad[own][2] * dz) / magdr
        nei_dot = -(grad[nei][0] * dx + grad[nei][1] * dy + grad[nei][2] * dz) / magdr
        residual = max(
            abs(slope - nei_dot) / (floor + abs(nei_dot)),
            abs(slope - own_dot) / (floor + abs(own_dot)),
        )
        if residual > error[own]:
            error[own] = residual
        if residual > error[nei]:
            error[nei] = residual
    ground_front = 0.0
    axis_front = 0.0
    zero_p = []
    zero_t = []
    for cell, ((x, y, z), p, temp) in enumerate(zip(xyz, pressure, temperature)):
        radius = math.hypot(x, z)
        if y < H0 and p > P_MARK:
            ground_front = max(ground_front, radius)
        if radius < H0 and p > P_MARK:
            axis_front = max(axis_front, y)
        if p == 0.0:
            zero_p.append(math.hypot(radius, y))
        if temp == 0.0:
            zero_t.append(math.hypot(radius, y))
    front = max(ground_front, axis_front)
    bands = {name: [] for name in ("charge", "behind", "front", "ahead", "far")}
    levels = {name: {} for name in bands}
    shells = {}
    for cell, ((x, y, z), lv, residual) in enumerate(zip(xyz, level, error)):
        dist = math.hypot(math.hypot(x, z), y)
        if dist < CHARGE_R:
            band = "charge"
        elif dist < front - H0:
            band = "behind"
        elif abs(dist - front) <= 0.5 * H0:
            band = "front"
        elif front + 0.25 * H0 < dist < front + 2.0 * H0:
            band = "ahead"
        elif dist > front + 3.0 * H0:
            band = "far"
        else:
            band = None
        if band is not None:
            bands[band].append(residual)
            levels[band][lv] = levels[band].get(lv, 0) + 1
        if y < H0:
            shell = shells.setdefault(lv, [dist, dist, 0])
            shell[0] = min(shell[0], dist)
            shell[1] = max(shell[1], dist)
            shell[2] += 1
    return {
        "case": case,
        "time": time_name,
        "cells": n_cells,
        "front_h0": front / H0,
        "negative_volume_cells": sum(1 for value in volume if value <= 0.0),
        "zero_p_cells": len(zero_p),
        "zero_p_nearest_h0": (min(zero_p) / H0) if zero_p else None,
        "zero_t_cells": len(zero_t),
        "zero_t_nearest_h0": (min(zero_t) / H0) if zero_t else None,
        "min_p": min(pressure),
        "min_T": min(temperature),
        "bands": {
            name: {**_stats(values), "levels": {str(k): levels[name][k] for k in sorted(levels[name])}}
            for name, values in bands.items()
        },
        "ground_shells_h0": {
            str(lv): {
                "min": shells[lv][0] / H0,
                "max": shells[lv][1] / H0,
                "cells": shells[lv][2],
            }
            for lv in sorted(shells)
        },
    }


def main() -> None:
    rows = []
    for case, times in CASES.items():
        for time_name in times:
            path = os.path.join(ROOT, case, time_name, "polyMesh", "owner")
            if not os.path.isfile(path):
                rows.append({"case": case, "time": time_name, "missing": True})
                continue
            rows.append(analyze(case, time_name))
            print(json.dumps(rows[-1]), flush=True)
    out = os.path.join(os.path.dirname(__file__), "stage2_error_bands.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=2)


if __name__ == "__main__":
    main()
