"""Initialize hemi_ref_L4 and report mass, energy, and refinement levels."""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dataclasses import replace

from generator_2d import Generator2D
from models_2d import CaseInputs2D
from physical_charge_geometry import physical_charge_geometry
from wsl_runtime import run_wsl_command

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
CASE = os.path.join(ROOT, "hemi_ref_L4")


def _field(path: str):
    text = open(path, encoding="utf-8", errors="replace").read()
    uniform = re.search(r"internalField\s+uniform\s+([^;]+);", text)
    if uniform:
        return ("uniform", float(uniform.group(1).split()[0]))
    listed = re.search(r"internalField\s+nonuniform\s+List<\w+>\s+(\d+)\s+\((.*?)\)", text, re.S)
    if not listed:
        return ("missing", None)
    values = [float(part) for part in listed.group(2).split()]
    return ("nonuniform", values)


def _labels(path: str):
    text = open(path, encoding="utf-8", errors="replace").read()
    listed = re.search(r"\n(\d+)\s+\((.*?)\)", text, re.S)
    if not listed:
        return None
    return [int(part) for part in listed.group(2).split()]


def _vectors(path: str):
    text = open(path, encoding="utf-8", errors="replace").read()
    start = re.search(r"internalField\s+nonuniform\s+List<vector>\s+(\d+)", text)
    if not start:
        return None
    body = text[start.end():]
    nums = []
    for line in body.splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped.startswith("("):
            nums.extend(float(part) for part in stripped.strip("()").split())
    return list(zip(nums[0::3], nums[1::3], nums[2::3]))


def main() -> int:
    charge = physical_charge_geometry(
        replace(CaseInputs2D(), charge_shape="Hemisphere", mass_kg=1.0, rho_charge=1630.0)
    )
    inputs = replace(
        CaseInputs2D(),
        charge_shape="Hemisphere",
        mass_kg=1.0,
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        height_of_burst=0.0,
        detonation_height=0.0,
        radius=4.0 * charge.radius_m,
        height=4.0 * charge.radius_m,
        cell_size=2.0 * charge.radius_m / 10.0,
        mesh_mode="Dynamic Mesh (AMR)",
        charge_seed_mode="Manual",
        charge_refinement_level=4,
        dyn_refine_max=4,
        cores=1,
        end_time_s=1.0e-4,
    )
    if "--measure" not in sys.argv:
        command = Generator2D(ROOT).initialization_command(inputs)
        command += " && postProcess -func writeCellVolumes && postProcess -func writeCellCentres"
        result = run_wsl_command(CASE, command, timeout_s=600)
        report = {"ok": result.ok, "exit_code": result.exit_code, "error": result.error}
        if not result.ok:
            tail = (result.stdout or "")[-2000:] + (result.stderr or "")[-2000:]
            report["tail"] = tail
            print(json.dumps(report, indent=2))
            return 1
    else:
        report = {"ok": True, "measured_existing": True}
        if not os.path.isfile(os.path.join(CASE, "0", "C")) and not os.path.isfile(
            os.path.join(CASE, "0", "Cx")
        ):
            centres = run_wsl_command(CASE, "postProcess -func writeCellCentres", timeout_s=120)
            report["centres_ok"] = centres.ok
            if not centres.ok:
                report["centres_tail"] = ((centres.stdout or "") + (centres.stderr or ""))[-1500:]
    alpha = _field(os.path.join(CASE, "0", "alpha.c4"))
    rho = _field(os.path.join(CASE, "0", "rho.c4"))
    volume = _field(os.path.join(CASE, "0", "V"))
    level_path = os.path.join(CASE, "0", "polyMesh", "cellLevel")
    if not os.path.isfile(level_path):
        level_path = os.path.join(CASE, "constant", "polyMesh", "cellLevel")
    levels = _labels(level_path) if os.path.isfile(level_path) else None
    count = len(alpha[1]) if alpha[0] == "nonuniform" else None
    if rho[0] == "uniform" and count:
        rho_values = [rho[1]] * count
    else:
        rho_values = rho[1]
    if alpha[0] == "nonuniform" and volume[0] == "nonuniform":
        import numpy as np

        a = np.asarray(alpha[1])
        r = np.asarray(rho_values)
        v = np.asarray(volume[1])
        sector_mass = float(np.sum(a * r * v))
        report.update({
            "cells": int(a.size),
            "charge_cells": int(np.count_nonzero(a > 1.0e-8)),
            "rho_min": float(np.min(r[a > 1.0e-8])) if np.any(a > 1.0e-8) else None,
            "rho_max": float(np.max(r[a > 1.0e-8])) if np.any(a > 1.0e-8) else None,
            "sector_mass_kg": sector_mass,
            "full_hemisphere_mass_kg": sector_mass * 36.0,
            "prescribed_energy_j": sector_mass * 36.0 * 4.29e6,
        })
    if levels:
        counts = {}
        for level in levels:
            counts[str(level)] = counts.get(str(level), 0) + 1
        report["level_counts"] = counts
        report["level_cells"] = len(levels)
    centre_path = os.path.join(CASE, "0", "C")
    centres = _vectors(centre_path) if os.path.isfile(centre_path) else None
    if centres and levels and len(centres) == len(levels):
        import math

        h0 = 2.0 * charge.radius_m / 10.0
        by_level = {}
        charge_levels = {}
        for (x, y, z), level, aval in zip(centres, levels, alpha[1] if alpha[0] == "nonuniform" else []):
            radius = math.hypot(x, z)
            dist = math.hypot(radius, y)
            slot = by_level.setdefault(int(level), [])
            slot.append(dist)
            if aval > 1.0e-8:
                charge_levels[int(level)] = charge_levels.get(int(level), 0) + 1
        report["charge_level_counts"] = {str(k): charge_levels[k] for k in sorted(charge_levels)}
        report["level_distance_m"] = {
            str(level): {
                "min": min(values),
                "max": max(values),
                "max_over_h0": max(values) / h0,
            }
            for level, values in sorted(by_level.items())
        }
        fine = by_level.get(4, [])
        coarse = by_level.get(0, [])
        if fine and coarse:
            outer_fine = max(fine)
            inner_coarse = min(coarse)
            report["fine_to_coarse_gap_h0"] = (inner_coarse - outer_fine) / h0
            report["outer_fine_h0"] = outer_fine / h0
            report["charge_radius_h0"] = charge.radius_m / h0
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
