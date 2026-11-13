"""Read-only audit of the keep-seed gauge spike and the interval-repeat identity."""
from __future__ import annotations

import hashlib
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stage2_remaining_measures import CHARGE_R, H0, P_MARK, ROOT, _labels, _points, _faces, _scalars, find_time_dir

P_ATM = 101325.0


def probe(case: str):
    path = os.path.join(ROOT, case, "postProcessing", "validationGauges2d", "0", "p")
    locs = []
    times = []
    rows = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("# Probe"):
                match = re.search(r"\(([^)]*)\)", line)
                locs.append(tuple(float(x) for x in match.group(1).split()))
                continue
            if not line.strip() or line.startswith("#"):
                continue
            vals = [float(x) for x in line.split()]
            times.append(vals[0])
            rows.append(vals[1:])
    return locs, np.asarray(times), np.asarray(rows)


def series_window(case: str, index: int, t0: float, t1: float) -> dict:
    _locs, times, values = probe(case)
    mask = (times >= t0) & (times <= t1)
    t = times[mask]
    y = values[mask, index]
    above = y > 40.0e6
    return {
        "n": int(t.size),
        "t_us": [round(float(t[0]) * 1e6, 3), round(float(t[-1]) * 1e6, 3)] if t.size else None,
        "max_MPa": round(float(y.max()) / 1e6, 2) if t.size else None,
        "t_max_us": round(float(t[int(np.argmax(y))]) * 1e6, 3) if t.size else None,
        "n_above_40MPa": int(np.sum(above)),
        "dt_us_median": round(float(np.median(np.diff(t))) * 1e6, 4) if t.size > 2 else None,
        "span_above_us": (
            round(float(t[above][-1] - t[above][0]) * 1e6, 3) if np.any(above) else 0.0
        ),
    }


def log_window(case: str, t0: float, t1: float) -> dict:
    text = open(os.path.join(ROOT, case, "log.blastFoam"), encoding="utf-8", errors="replace").read()
    events = []
    current = None
    for line in text.splitlines():
        match = re.match(r"Time = ([0-9.eE+-]+)", line)
        if match:
            current = float(match.group(1))
            continue
        if current is None or not (t0 <= current <= t1):
            continue
        if line.startswith("Refined from") or line.startswith("Unrefined from") or line.startswith("max(p)"):
            events.append(f"{current:.6e} {line.strip()}")
    return {"n_events": len(events), "events": events}


def nearest_ground(case: str, time_name: float, radius: float) -> dict:
    time_dir = find_time_dir(case, time_name)
    # Face-averaged centres are already implemented in load_mesh, but a nearest
    # search only needs centres, level and p.
    from stage2_remaining_measures import load_mesh

    mesh = load_mesh(time_dir)
    best = None
    band = []
    for xyz, level, pressure in zip(mesh["centres"], mesh["level"], mesh["pressure"]):
        x, y, z = xyz
        radial = (x * x + z * z) ** 0.5
        if y >= H0:
            continue
        dist = abs(radial - radius)
        if dist < 0.003:
            band.append(pressure)
        if best is None or dist < best[0]:
            best = (dist, radial, y, level, pressure)
    return {
        "time": os.path.basename(time_dir),
        "nearest_dr_m": best[0],
        "r_m": best[1],
        "y_m": best[2],
        "level": int(best[3]),
        "p_MPa": round(best[4] / 1e6, 3),
        "band_max_MPa": round(max(band) / 1e6, 3) if band else None,
        "band_n": len(band),
    }


def legacy_front(case: str, target: float) -> dict:
    from stage2_remaining_measures import load_mesh

    time_dir = find_time_dir(case, target)
    mesh = load_mesh(time_dir)
    front = 0.0
    fine = 0.0
    n4 = 0
    for (x, y, z), level, pressure in zip(mesh["centres"], mesh["level"], mesh["pressure"]):
        radial = (x * x + z * z) ** 0.5
        dist = (radial * radial + y * y) ** 0.5
        if level == 4:
            n4 += 1
            fine = max(fine, dist)
        if y < H0 and pressure > P_MARK:
            front = max(front, radial)
        if radial < H0 and pressure > P_MARK:
            front = max(front, y)
    return {
        "time": os.path.basename(time_dir),
        "cells": len(mesh["level"]),
        "level4": n4,
        "front_h0": round(front / H0, 4),
        "level4_extent_h0": round(fine / H0, 4),
        "lead_h0": round((fine - front) / H0, 4),
    }


def file_hash(path: str) -> str:
    data = open(path, "rb").read()
    return hashlib.sha256(data).hexdigest()[:12]


def main() -> None:
    print("PROBE_WINDOWS")
    for case in ("hemi_keep_seed", "hemi_ref_L4"):
        for index in (0, 8, 9, 10, 14):
            print(case, index, series_window(case, index, 3.0e-5, 4.0e-5))
    print("LOG_KEEP")
    window = log_window("hemi_keep_seed", 3.6e-5, 4.0e-5)
    print("n", window["n_events"])
    for line in window["events"]:
        print(line)
    print("FIELDS")
    for case, times in (
        ("hemi_keep_seed", (3.8e-5, 4.0e-5)),
        ("hemi_ref_L4", (4.0e-5,)),
    ):
        for time_name in times:
            print(case, nearest_ground(case, time_name, 0.187955))
    locs, times, values = probe("hemi_keep_seed")
    for stamp in (3.8e-5, 4.0e-5):
        idx = int(np.argmin(np.abs(times - stamp)))
        print(
            "probe9_at",
            stamp,
            "t",
            float(times[idx]),
            "MPa",
            round(float(values[idx, 9]) / 1e6, 3),
        )
    print("LEGACY_FRONT")
    for case in ("hemi_ref_L4", "hemi_ivrep_3_a", "hemi_interval_12_long", "hemi_ivrep_12_a"):
        print(case, legacy_front(case, 4.0e-5))
    names = [
        "hemi_ref_L4",
        "hemi_keep_seed",
        "hemi_interval_12_long",
        "hemi_ivrep_3_a",
        "hemi_ivrep_3_b",
        "hemi_ivrep_3_c",
        "hemi_ivrep_12_a",
        "hemi_ivrep_12_b",
        "hemi_ivrep_12_c",
    ]
    rels = [
        os.path.join("system", "controlDict"),
        os.path.join("constant", "dynamicMeshDict"),
        os.path.join("constant", "phaseProperties"),
        os.path.join("system", "fvSchemes"),
        os.path.join("system", "fvSolution"),
    ]
    print("HASHES")
    for name in names:
        row = {}
        for rel in rels:
            path = os.path.join(ROOT, name, rel)
            row[rel.replace("\\", "/")] = file_hash(path) if os.path.isfile(path) else "MISSING"
        print(name, row)


if __name__ == "__main__":
    main()
