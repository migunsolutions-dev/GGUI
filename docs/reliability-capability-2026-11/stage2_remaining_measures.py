"""Read-only Stage 2 measures on saved cases.

Gauge histories, full-front cascade width, wake level counts, and the
pressure-floor location. Does not write into a case directory.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys

import numpy as np

CHARGE_R = 0.06641271894185598
H0 = 2.0 * CHARGE_R / 10.0
P_MARK = 1.5 * 101325.0
P_ATM = 101325.0
T_CUT = 4.0e-5
ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
MID_ANGLE = math.pi / 4.0
MID_HALF_WIDTH = math.radians(8.0)


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _counted_body(text: str) -> str:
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
    for line in _counted_body(_read(path)).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(int(stripped))
    return values


def _points(path: str):
    pts = []
    for line in _counted_body(_read(path)).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped.startswith("("):
            x, y, z = (float(part) for part in stripped.strip("()").split())
            pts.append((x, y, z))
    return pts


def _faces(path: str):
    faces = []
    for line in _counted_body(_read(path)).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if "(" in stripped:
            inside = stripped[stripped.index("(") + 1:stripped.rindex(")")]
            faces.append([int(part) for part in inside.split()])
    return faces


def find_time_dir(case: str, target: float) -> str:
    case_dir = os.path.join(ROOT, case)
    best = None
    best_err = None
    for name in os.listdir(case_dir):
        try:
            value = float(name)
        except ValueError:
            continue
        err = abs(value - target)
        if best_err is None or err < best_err:
            best, best_err = name, err
    if best is None or best_err > 1.0e-8:
        raise FileNotFoundError(f"{case} has no time near {target}")
    return os.path.join(case_dir, best)


def load_mesh(time_dir: str):
    pts = _points(os.path.join(time_dir, "polyMesh", "points"))
    faces = _faces(os.path.join(time_dir, "polyMesh", "faces"))
    owner = _labels(os.path.join(time_dir, "polyMesh", "owner"))
    neighbour_path = os.path.join(time_dir, "polyMesh", "neighbour")
    neighbour = _labels(neighbour_path) if os.path.isfile(neighbour_path) else []
    n_cells = max(owner) + 1
    acc = [[0.0, 0.0, 0.0, 0] for _ in range(n_cells)]
    cell_faces = [[] for _ in range(n_cells)]
    face_centres = []
    for face_i, (face, cell) in enumerate(zip(faces, owner)):
        sx = sy = sz = 0.0
        for point in face:
            x, y, z = pts[point]
            sx += x
            sy += y
            sz += z
        n = float(len(face))
        centre = (sx / n, sy / n, sz / n)
        face_centres.append(centre)
        slot = acc[cell]
        slot[0] += centre[0]
        slot[1] += centre[1]
        slot[2] += centre[2]
        slot[3] += 1
        cell_faces[cell].append(face_i)
    for face_i, (face, cell) in enumerate(zip(faces, neighbour)):
        if cell < 0:
            continue
        cell_faces[cell].append(face_i)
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
    centres = []
    for sx, sy, sz, count in acc:
        centres.append((sx / count, sy / count, sz / count))
    level = _labels(os.path.join(time_dir, "polyMesh", "cellLevel"))
    pressure = _scalars(os.path.join(time_dir, "p"))
    return {
        "centres": centres,
        "face_centres": face_centres,
        "cell_faces": cell_faces,
        "level": level,
        "pressure": pressure,
    }


def _coord(x, y, z, kind: str) -> float:
    radius = math.hypot(x, z)
    if kind == "ground":
        return radius
    if kind == "axis":
        return y
    return math.hypot(radius, y)


def _in_sector(x, y, z, kind: str) -> bool:
    radius = math.hypot(x, z)
    if kind == "ground":
        return y < H0
    if kind == "axis":
        return radius < H0
    if radius + y <= 0.0:
        return False
    return abs(math.atan2(y, radius) - MID_ANGLE) <= MID_HALF_WIDTH


def sector_report(mesh, kind: str) -> dict:
    centres = mesh["centres"]
    level = mesh["level"]
    pressure = mesh["pressure"]
    selected = []
    front = 0.0
    for index, (xyz, lv, pval) in enumerate(zip(centres, level, pressure)):
        if not _in_sector(*xyz, kind):
            continue
        coord = _coord(*xyz, kind)
        selected.append((index, coord, lv, pval))
        if pval > P_MARK:
            front = max(front, coord)
    by_level = {}
    for _index, coord, lv, _pval in selected:
        by_level.setdefault(lv, []).append(coord)
    edge = max(by_level.get(4, [0.0]))
    edge_cell = None
    for index, coord, lv, _pval in selected:
        if lv == 4 and (edge_cell is None or coord > edge_cell[1]):
            edge_cell = (index, coord)
    face_edge = edge
    if edge_cell is not None:
        for face_i in mesh["cell_faces"][edge_cell[0]]:
            face_edge = max(face_edge, _coord(*mesh["face_centres"][face_i], kind))
    bands = {}
    for lv, coords in sorted(by_level.items()):
        outside = [coord for coord in coords if coord + 1.0e-9 >= edge]
        if not outside:
            continue
        bands[str(lv)] = {
            "min_h0": round(min(outside) / H0, 4),
            "max_h0": round(max(outside) / H0, 4),
            "span_h0": round((max(outside) - min(outside)) / H0, 4),
            "past_edge_h0": round((min(outside) - edge) / H0, 4),
            "cells": len(outside),
        }
    wake_levels = {}
    if front > 0.0:
        for _index, coord, lv, _pval in selected:
            if coord < front - 2.0 * H0:
                wake_levels[lv] = wake_levels.get(lv, 0) + 1
    return {
        "cells": len(selected),
        "front_h0": round(front / H0, 4),
        "level4_centre_h0": round(edge / H0, 4),
        "level4_outer_face_h0": round(face_edge / H0, 4),
        "lead_centre_h0": round((edge - front) / H0, 4),
        "lead_face_h0": round((face_edge - front) / H0, 4),
        "front_outside_level4_face": bool(front > face_edge + 1.0e-6),
        "bands_from_level4_edge": bands,
        "wake_beyond_2h0": {str(k): wake_levels[k] for k in sorted(wake_levels)},
    }


def floor_report(mesh) -> dict:
    centres = mesh["centres"]
    level = mesh["level"]
    pressure = mesh["pressure"]
    front = 0.0
    for (x, y, z), pval in zip(centres, pressure):
        radius = math.hypot(x, z)
        if y < H0 and pval > P_MARK:
            front = max(front, radius)
        if radius < H0 and pval > P_MARK:
            front = max(front, y)
    zeros = []
    min_p = min(pressure) if pressure else None
    for (x, y, z), lv, pval in zip(centres, level, pressure):
        if pval > 0.0:
            continue
        dist = math.hypot(math.hypot(x, z), y)
        zeros.append((dist, lv))
    levels = {}
    in_charge = 0
    nearest = None
    for dist, lv in zeros:
        levels[lv] = levels.get(lv, 0) + 1
        if dist <= CHARGE_R:
            in_charge += 1
        behind = front - dist
        if nearest is None or behind < nearest:
            nearest = behind
    return {
        "cells": len(pressure),
        "min_p": min_p,
        "exact_zero_p": len(zeros),
        "zero_in_charge": in_charge,
        "zero_levels": {str(k): levels[k] for k in sorted(levels)},
        "front_h0": round(front / H0, 4),
        "nearest_zero_behind_front_h0": None if nearest is None else round(nearest / H0, 4),
        "zero_all_level4": bool(zeros) and set(levels) == {4},
    }


def measure_mesh(case: str, target: float) -> dict:
    time_dir = find_time_dir(case, target)
    mesh = load_mesh(time_dir)
    levels = {}
    for lv in mesh["level"]:
        levels[lv] = levels.get(lv, 0) + 1
    return {
        "case": case,
        "time": os.path.basename(time_dir),
        "cells": len(mesh["level"]),
        "levels": {str(k): levels[k] for k in sorted(levels)},
        "sectors": {
            kind: sector_report(mesh, kind) for kind in ("ground", "mid", "axis")
        },
        "floor": floor_report(mesh),
    }


def _probe_table(path: str):
    locations = []
    times = []
    rows = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("# Probe"):
                match = re.search(r"\(([^)]*)\)", line)
                parts = match.group(1).split()
                locations.append(tuple(float(part) for part in parts))
                continue
            if not line.strip() or line.startswith("#"):
                continue
            values = [float(part) for part in line.split()]
            times.append(values[0])
            rows.append(values[1:])
    array = np.asarray(rows, dtype=float)
    return locations, np.asarray(times, dtype=float), array


def _impulse(times: np.ndarray, values: np.ndarray, t_cut: float) -> float:
    mask = times <= t_cut + 1.0e-12
    t = times[mask]
    y = np.maximum(values[mask] - P_ATM, 0.0)
    if t.size < 2:
        return 0.0
    return float(np.trapezoid(y, t))


def gauge_pair(case_a: str, case_b: str, t_cut: float = T_CUT) -> dict:
    path_a = os.path.join(ROOT, case_a, "postProcessing", "validationGauges2d", "0", "p")
    path_b = os.path.join(ROOT, case_b, "postProcessing", "validationGauges2d", "0", "p")
    loc_a, time_a, val_a = _probe_table(path_a)
    loc_b, time_b, val_b = _probe_table(path_b)
    if len(loc_a) != len(loc_b):
        raise RuntimeError(f"probe count {len(loc_a)} vs {len(loc_b)}")
    probes = []
    for index, (left, right) in enumerate(zip(loc_a, loc_b)):
        radius = math.hypot(left[0], left[2])
        series_a = val_a[:, index]
        series_b = val_b[:, index]
        on_a = np.interp(time_a[time_a <= t_cut], time_b, series_b, left=series_b[0], right=series_b[-1])
        base = series_a[time_a <= t_cut]
        base_t = time_a[time_a <= t_cut]
        delta = on_a - base
        peak_a = float(base.max()) if base.size else float(series_a.max())
        peak_b = float(series_b[time_b <= t_cut].max())
        probes.append({
            "index": index,
            "radius_m": radius,
            "peak_a": peak_a,
            "peak_b": peak_b,
            "peak_rel": (peak_b - peak_a) / peak_a if peak_a else None,
            "impulse_a": _impulse(time_a, series_a, t_cut),
            "impulse_b": _impulse(time_b, series_b, t_cut),
            "history_max_abs_pa": float(np.max(np.abs(delta))) if delta.size else 0.0,
            "history_rms_pa": float(np.sqrt(np.mean(delta * delta))) if delta.size else 0.0,
            "open_at_cut_a": bool(base.size and base[-1] > 1.01 * P_ATM),
            "open_at_cut_b": bool(series_b[time_b <= t_cut][-1] > 1.01 * P_ATM),
            "samples_a": int(base_t.size),
        })
    reached = [row for row in probes if row["peak_a"] > 1.05 * P_ATM or row["peak_b"] > 1.05 * P_ATM]
    def _span(key):
        values = [row[key] for row in reached]
        return {
            "min": min(values),
            "median": float(np.median(values)),
            "max": max(values),
        }
    impulses = []
    for row in reached:
        if row["impulse_a"] > 0.0:
            impulses.append((row["impulse_b"] - row["impulse_a"]) / row["impulse_a"])
    return {
        "case_a": case_a,
        "case_b": case_b,
        "t_cut_s": t_cut,
        "probes": len(probes),
        "radius_m": [probes[0]["radius_m"], probes[-1]["radius_m"]],
        "time_a": [float(time_a[0]), float(time_a[-1]), int(time_a.size)],
        "time_b": [float(time_b[0]), float(time_b[-1]), int(time_b.size)],
        "reached": len(reached),
        "peak_rel": _span("peak_rel") if reached else None,
        "impulse_rel": {
            "min": min(impulses),
            "median": float(np.median(impulses)),
            "max": max(impulses),
        } if impulses else None,
        "history_max_abs_pa": _span("history_max_abs_pa") if reached else None,
        "history_rms_pa": _span("history_rms_pa") if reached else None,
        "open_at_cut": {
            "a": sum(row["open_at_cut_a"] for row in reached),
            "b": sum(row["open_at_cut_b"] for row in reached),
        },
        "inner": probes[0],
        "outer": probes[-1],
    }


MESH_JOBS = (
    ("hemi_ref_L4", 1.0e-5),
    ("hemi_ref_L4", 2.0e-5),
    ("hemi_ref_L4", 4.0e-5),
    ("hemi_keep_seed", 2.0e-5),
    ("hemi_keep_seed", 4.0e-5),
    ("hemi_interval_12_long", 2.0e-5),
    ("hemi_interval_12_long", 4.0e-5),
    ("hemi_domain_4d_long", 2.0e-5),
    ("hemi_domain_4d_long", 4.0e-5),
    ("hemi_buffer_6", 1.0e-5),
)


def main() -> int:
    report = {
        "gauges": gauge_pair("hemi_ref_L4", "hemi_keep_seed"),
        "meshes": [],
    }
    print("GAUGES", json.dumps(report["gauges"]), flush=True)
    for case, target in MESH_JOBS:
        print(f"MESH {case} {target}", flush=True)
        row = measure_mesh(case, target)
        report["meshes"].append(row)
        print("MESH_DONE", json.dumps({"case": case, "time": row["time"], "cells": row["cells"], "floor": row["floor"], "ground": row["sectors"]["ground"]["lead_centre_h0"], "mid": row["sectors"]["mid"]["lead_centre_h0"], "axis": row["sectors"]["axis"]["lead_centre_h0"], "outside": any(row["sectors"][k]["front_outside_level4_face"] for k in row["sectors"])}), flush=True)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage2_remaining_measures.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print("WROTE", out, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
