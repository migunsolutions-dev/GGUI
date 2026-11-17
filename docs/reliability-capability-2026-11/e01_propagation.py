"""Short Ideal-Gas propagation at the two meshes already measured in E-01.

The corrected cases use the current generator. The baseline cases are the same
meshes with the recorded pre-correction density restored by hand in
setFieldsDict, then setFields is run again. Mass and added energy differ on
purpose. A difference in the gauge trace shows the effect of that change. It
does not establish that the corrected source is physically adequate.

JWL cases are not generated here.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys

import numpy as np
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from axisymmetric_2d import FIXED_MESH
from charge_seed_plan import SEED_MODE_OFF
from generator_2d import Generator2D, WEDGE_HALF_ANGLE_DEG
from ig_source_state import direct_axisymmetric_burst
from models import SOURCE_MODEL_IG
from models_2d import CaseInputs2D, ProbePoint2D
from remap_snapshot_1d import _parse_internal_field
from wsl_runtime import run_wsl_command

REVOLUTION = 360.0 / (2.0 * WEDGE_HALF_ANGLE_DEG)
ROOT = os.path.join(os.environ.get("TEMP", "."), "ggui_e01_propagation")
GAMMA = 1.4
END_TIME = 1.2e-4
PROBE = ProbePoint2D("P1", 0.10, 0.20)


def _values(path: str) -> np.ndarray:
    array, uniform = _parse_internal_field(path, is_vector=False)
    if array is not None:
        return np.asarray(array, dtype=float)
    if uniform is None:
        raise RuntimeError(f"unreadable field {path}")
    return np.asarray([float(uniform)], dtype=float)


def _broadcast(values: np.ndarray, n: int) -> np.ndarray:
    if values.size == 1:
        return np.full(n, float(values[0]))
    if values.size != n:
        raise RuntimeError(f"field length {values.size} != {n}")
    return values


def _latest_time(case: str) -> str:
    names = []
    for name in os.listdir(case):
        path = os.path.join(case, name, "rho")
        try:
            names.append((float(name), name))
        except ValueError:
            continue
        if not os.path.isfile(path):
            names.pop()
    if not names:
        raise RuntimeError(f"no rho time in {case}")
    return max(names)[1]


def measure(case: str, time_name: str) -> dict:
    folder = os.path.join(case, time_name)
    volume = _values(os.path.join(case, "0", "V"))
    rho = _broadcast(_values(os.path.join(folder, "rho")), volume.size)
    pressure = _broadcast(_values(os.path.join(folder, "p")), volume.size)
    full = volume * REVOLUTION
    ambient = float(np.min(rho))
    source = float(np.max(rho))
    mask = rho > 0.5 * (ambient + source) if time_name == "0" else np.ones(rho.shape, dtype=bool)
    mass = float(np.sum(rho * full))
    e = pressure / ((GAMMA - 1.0) * rho)
    e_ambient = float(np.min(e))
    if time_name == "0":
        added = float(np.sum((e[mask] - e_ambient) * rho[mask] * full[mask]))
        selected = int(np.count_nonzero(mask))
    else:
        added = None
        selected = None
    return {
        "time": time_name,
        "cells": int(volume.size),
        "selected_cells": selected,
        "domain_mass_kg": mass,
        "added_energy_j": added,
        "max_rho": source,
        "min_rho": ambient,
        "max_p": float(np.max(pressure)),
    }


def _patch_nominal(case: str, burst) -> None:
    path = os.path.join(case, "system", "setFieldsDict")
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    match = re.search(
        r"sphereToCell.*?fieldValues \(volScalarFieldValue rho ([0-9.eE+-]+) "
        r"volScalarFieldValue p ([0-9.eE+-]+)\)",
        text,
        re.S,
    )
    if match is None:
        raise RuntimeError(f"sphere region missing in {path}")
    nominal_p = (burst.gamma - 1.0) * 1630.0 * burst.e_source
    old = (
        f"volScalarFieldValue rho {match.group(1)} "
        f"volScalarFieldValue p {match.group(2)}"
    )
    new = (
        f"volScalarFieldValue rho {1630.0:.12g} "
        f"volScalarFieldValue p {nominal_p:.12g}"
    )
    if text.count(old) != 1:
        raise RuntimeError("nominal patch was not unique")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text.replace(old, new, 1))


def _probe_peak(case: str) -> dict:
    peaks = []
    root = os.path.join(case, "postProcessing")
    if not os.path.isdir(root):
        return {"probe_samples": 0}
    for dirpath, _dirs, files in os.walk(root):
        if "p" not in files:
            continue
        path = os.path.join(dirpath, "p")
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                parts = line.split()
                if len(parts) < 2 or parts[0].startswith("#"):
                    continue
                try:
                    peaks.append((float(parts[0]), float(parts[1])))
                except ValueError:
                    continue
    if not peaks:
        return {"probe_samples": 0}
    when, value = max(peaks, key=lambda item: item[1])
    return {
        "probe_samples": len(peaks),
        "probe_peak_p": value,
        "probe_peak_time": when,
        "probe_last_time": peaks[-1][0],
        "probe_last_p": peaks[-1][1],
    }


def _solver_report(case: str, result) -> dict:
    log_path = os.path.join(case, "log.blastFoam")
    text = ""
    if os.path.isfile(log_path):
        with open(log_path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    times = [float(item) for item in re.findall(r"^Time = ([0-9.eE+-]+)", text, re.M)]
    fatal = "FOAM FATAL" in text or "Floating point exception" in text
    return {
        "exit_code": result.exit_code,
        "ok": result.ok and not fatal,
        "fatal": fatal,
        "last_time": times[-1] if times else None,
        "time_writes": len(times),
        "log_tail": text[-800:],
    }


def main() -> int:
    if os.path.isdir(ROOT):
        shutil.rmtree(ROOT)
    os.makedirs(ROOT)
    burst = direct_axisymmetric_burst(
        mass_kg=1.0,
        rho_charge=1630.0,
        energy_j_per_kg=4.29e6,
        p_atm=101325.0,
        t_atm=288.15,
    )
    gen = Generator2D(ROOT)
    rows = []
    for dx, tag in ((0.015, "dx15mm"), (0.010, "dx10mm")):
        inputs = replace(
            CaseInputs2D(),
            source_model=SOURCE_MODEL_IG,
            initialization_source="Direct Charge",
            mesh_mode=FIXED_MESH,
            cell_size=dx,
            radius=0.30,
            height=0.40,
            height_of_burst=0.20,
            mass_kg=1.0,
            rho_charge=1630.0,
            energy_j_per_kg=4.29e6,
            charge_seed_mode=SEED_MODE_OFF,
            charge_refinement_level=0,
            cores=1,
            end_time_s=END_TIME,
            write_interval_time=4.0e-5,
            probes=(PROBE,),
        )
        corrected_name = f"ig_{tag}_corrected"
        corrected = gen.generate(corrected_name, inputs)
        init = run_wsl_command(
            corrected,
            gen.initialization_command(inputs) + " && postProcess -func writeCellVolumes",
            timeout_s=300,
        )
        baseline = os.path.join(ROOT, f"ig_{tag}_baseline")
        shutil.copytree(corrected, baseline)
        _patch_nominal(baseline, burst)
        baseline_init = run_wsl_command(
            baseline,
            "setFields && postProcess -func writeCellVolumes",
            timeout_s=300,
        )
        for label, case, init_result in (
            ("corrected", corrected, init),
            ("baseline", baseline, baseline_init),
        ):
            row = {
                "mesh": tag,
                "representation": label,
                "case": case,
                "init_ok": init_result.ok,
                "init_exit": init_result.exit_code,
                "nominal_density": 1630.0,
                "requested_mass_kg": 1.0,
                "requested_added_energy_j": 4.29e6,
                "recorded_baseline_mass_kg": 0.8597538336533372 if tag == "dx15mm" else 1.0189675065514816,
            }
            if init_result.ok:
                row["initialized"] = measure(case, "0")
            else:
                row["init_tail"] = (init_result.stderr or init_result.stdout or "")[-1000:]
                rows.append(row)
                print(json.dumps(row, default=str)[:2000])
                continue
            solved = run_wsl_command(case, "blastFoam", timeout_s=500)
            row["solver"] = _solver_report(case, solved)
            row["probe"] = _probe_peak(case)
            try:
                row["final"] = measure(case, _latest_time(case))
            except Exception as exc:
                row["final_error"] = str(exc)
            rows.append(row)
            printable = {k: v for k, v in row.items() if k not in ("solver",)}
            printable["solver"] = {k: v for k, v in row["solver"].items() if k != "log_tail"}
            print(json.dumps(printable, default=str))
    out = os.path.join(ROOT, "e01_propagation.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=2, default=str)
    print("wrote", out)
    return 0 if all(row.get("init_ok") and row.get("solver", {}).get("ok") for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
