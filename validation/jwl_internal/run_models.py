"""Compare blastFoam JWL activation models on one TNT case. No production edits."""
from __future__ import annotations

import json
import re
import shutil
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "validation" / "viper_1d"))

from models import SOURCE_MODEL_JWL, CaseInputs1D
from viper_compare.extract import (
    arrival_time,
    as_overpressure,
    derived_positive_impulse,
    peak_overpressure,
)
from viper_compare.ggui_run import generate_case, run_allrun_with_optional_watchdog
import run_compare as rc

OUT = Path(__file__).resolve().parent / "results"
P_ATM = 101325.0
ARRIVAL_PA = 8000.0
GAUGES = (0.25, 0.50, 0.75)
TNT = {
    "rho": 1630.0,
    "A": 371.2e9,
    "B": 3.23e9,
    "R1": 4.15,
    "R2": 0.95,
    "omega": 0.30,
    "E0": 4.29e6,
}
# Constructor requires Pcj. burnModel programmed does not use it.
PROGRAMMED_PCJ_PA = 2.1e10
MODELS = ("pressureBased", "linear", "programmed")


def _inputs() -> CaseInputs1D:
    return CaseInputs1D(
        radius=1.0,
        cell_size=0.001,
        p_atm=P_ATM,
        t_atm=288.0,
        mass_kg=1.0,
        rho_charge=TNT["rho"],
        energy_j_per_kg=TNT["E0"],
        material_props=dict(TNT),
        max_cfl=0.5,
        end_time_s=0.005,
        write_interval_s=0.0,
        n_probes=50,
        probe_write_interval_steps=1,
        gauge_locations=tuple((r, f"G{r:.2f}") for r in GAUGES),
        material_name="TNT",
        source_model=SOURCE_MODEL_JWL,
        stop_mode="terminate",
        stop_radius_m=1.0,
        remap_for_2d=False,
    )


def _patch(text: str, model: str) -> str:
    if model == "pressureBased":
        return text
    e0 = re.search(r"E0\s+([0-9.eE+-]+)", text).group(1)
    points = re.search(r"points\s+(\(\([^)]*\)\))", text).group(1)
    radius = re.search(r"radius\s+([0-9.eE+-]+)", text).group(1)
    if model == "linear":
        block = (
            "    activationModel linear;\n"
            "    initiation\n"
            "    {\n"
            f"        E0 {e0};\n"
            "        useCOM no;\n"
            f"        points {points};\n"
            f"        radius {radius};\n"
            "        vDet 7850;\n"
            "    }\n"
        )
    elif model == "programmed":
        block = (
            "    activationModel programmedIgnition;\n"
            "    initiation\n"
            "    {\n"
            f"        E0 {e0};\n"
            "        useCOM no;\n"
            f"        points {points};\n"
            f"        radius {radius};\n"
            "        vDet 7850;\n"
            f"        Pcj {PROGRAMMED_PCJ_PA:.8g};\n"
            "        burnModel programmed;\n"
            "    }\n"
        )
    else:
        raise ValueError(model)
    start = text.index("    activationModel ")
    end = text.index("    residualRho", start)
    return text[:start] + block + text[end:]


def _foam_scalar(path: Path) -> np.ndarray:
    text = path.read_text(encoding="utf-8", errors="replace")
    marker = "internalField"
    body = text[text.index(marker) :]
    if "nonuniform" not in body.split(";", 1)[0]:
        value = float(re.search(r"uniform\s+([0-9.eE+-]+)", body).group(1))
        return np.array([value])
    start = body.index("(")
    end = body.index(")", start)
    return np.fromstring(body[start + 1 : end], sep=" ")


def _cell_radii(case: Path, n_cells: int) -> np.ndarray:
    points = _foam_vectors(case / "constant" / "polyMesh" / "points")
    faces = _foam_faces(case / "constant" / "polyMesh" / "faces")
    owner = _foam_labels(case / "constant" / "polyMesh" / "owner")
    acc = np.zeros((n_cells, 3))
    count = np.zeros(n_cells)
    for face, cell in enumerate(owner):
        if cell >= n_cells:
            continue
        pts = points[faces[face]]
        acc[cell] += pts.mean(axis=0)
        count[cell] += 1
    centre = acc / np.maximum(count, 1.0)[:, None]
    return np.sqrt(np.sum(centre * centre, axis=1))


def _foam_labels(path: Path) -> np.ndarray:
    text = path.read_text(encoding="utf-8", errors="replace")
    start = text.index("(")
    end = text.rindex(")")
    return np.fromstring(text[start + 1 : end], sep=" ", dtype=int)


def _foam_vectors(path: Path) -> np.ndarray:
    text = path.read_text(encoding="utf-8", errors="replace")
    start = text.index("(")
    end = text.rindex(")")
    nums = re.findall(r"[-+0-9.eE]+", text[start + 1 : end])
    return np.asarray(nums, dtype=float).reshape(-1, 3)


def _foam_faces(path: Path) -> list:
    text = path.read_text(encoding="utf-8", errors="replace")
    start = text.index("(")
    end = text.rindex(")")
    faces = []
    for match in re.finditer(r"\d+\(([^)]*)\)", text[start + 1 : end]):
        faces.append([int(v) for v in match.group(1).split()])
    return faces


def _shell_volumes(radius: np.ndarray, r_outer: float) -> np.ndarray:
    order = np.argsort(radius)
    r = radius[order]
    keep = r <= r_outer + 1e-9
    r = r[keep]
    faces = np.empty(r.size + 1)
    faces[0] = 0.0
    if r.size:
        faces[1:-1] = 0.5 * (r[:-1] + r[1:])
        faces[-1] = min(float(r_outer), float(r[-1] + (r[-1] - r[-2] if r.size > 1 else r[-1])))
    faces = np.maximum.accumulate(faces)
    dvol = (4.0 / 3.0) * np.pi * (faces[1:] ** 3 - faces[:-1] ** 3)
    full = np.zeros(radius.size)
    full[order[keep]] = dvol
    return full


def _integrate(case: Path) -> dict:
    times = []
    for child in case.iterdir():
        if child.is_dir():
            try:
                times.append((float(child.name), child))
            except ValueError:
                continue
    if not times:
        return {}
    latest = max(times, key=lambda item: item[0])[1]
    rho = _foam_scalar(latest / "rho")
    energy = _foam_scalar(latest / "rhoE")
    radius = _cell_radii(case, rho.size)
    dvol = _shell_volumes(radius, 1.0)
    return {
        "time_s": float(latest.name),
        "mass_kg": float(np.sum(rho * dvol)),
        "energy_j": float(np.sum(energy * dvol)),
        "n_cells": int(rho.size),
        "r_min_m": float(radius.min()),
        "r_max_m": float(radius.max()),
    }


def _log_stats(case: Path) -> dict:
    text = (case / "log.blastFoam").read_text(encoding="utf-8", errors="replace")
    dts = [float(v) for v in re.findall(r"deltaT = ([0-9.eE+-]+)", text)]
    execs = re.findall(r"ExecutionTime = ([0-9.]+) s", text)
    mins = [float(v) for v in re.findall(r"min\(p\): ([0-9.eE+-]+)", text)]
    return {
        "min_deltaT_s": min(dts) if dts else None,
        "n_steps": len(dts),
        "solver_execution_s": float(execs[-1]) if execs else None,
        "min_p_pa": min(mins) if mins else None,
        "warnings": text.count("FOAM Warning"),
        "fatal": "FOAM FATAL" in text,
        "ended": text.rstrip().endswith("End"),
    }


def _overshoot(times, values) -> dict:
    over = as_overpressure(values, P_ATM)
    hit = np.where(over >= ARRIVAL_PA)[0]
    if hit.size == 0:
        return {"overshoot_ratio": None, "secondary_peaks": 0}
    start = int(hit[0])
    peak_i = start + int(np.argmax(over[start:]))
    after = over[peak_i : peak_i + 40]
    baseline = float(np.median(after[10:])) if after.size > 15 else float(over[peak_i])
    ratio = None
    if baseline > 1.0:
        ratio = float((over[peak_i] - baseline) / baseline)
    # Secondary humps: local maxima after the shock crest, above 20% of the peak.
    secondary = 0
    peak = float(over[peak_i])
    window = over[peak_i + 5 :]
    if window.size > 4 and peak > 0:
        for i in range(1, window.size - 1):
            if window[i] >= window[i - 1] and window[i] > window[i + 1] and window[i] > 0.2 * peak:
                secondary += 1
    return {"overshoot_ratio": ratio, "secondary_peaks": secondary}


def _metrics(case: Path) -> list:
    radii, times, values = rc._read_ggui_gauge(str(case), "p")
    rows = []
    for radius in GAUGES:
        if not radii:
            rows.append({"radius_m": radius})
            continue
        index = int(np.argmin(np.abs(np.asarray(radii) - radius)))
        series = values[:, index]
        duration, note = rc._positive_duration(times, series, P_ATM)
        peak, _t = peak_overpressure(times, series, P_ATM)
        rows.append(
            {
                "radius_m": float(radius),
                "probe_radius_m": float(radii[index]),
                "arrival_s": arrival_time(times, series, P_ATM, ARRIVAL_PA),
                "peak_pa": peak,
                "impulse_pas": derived_positive_impulse(times, series, P_ATM),
                "duration_s": duration,
                "duration_note": note,
                **_overshoot(times, series),
            }
        )
    return rows


def _plot(curves: dict) -> None:
    fig, axes = plt.subplots(len(GAUGES), 1, figsize=(8.4, 7.2), sharex=False)
    colors = {"pressureBased": "#1f4e79", "linear": "#c45911", "programmed": "#548235"}
    for ax, radius in zip(axes, GAUGES):
        for name, (times, values, probe_radii) in curves.items():
            if not probe_radii:
                continue
            index = int(np.argmin(np.abs(np.asarray(probe_radii) - radius)))
            over = as_overpressure(values[:, index], P_ATM) / 1e6
            ax.plot(np.asarray(times) * 1e3, over, label=name, color=colors[name], lw=1.2)
        ax.set_ylabel("Overpressure (MPa)")
        ax.set_title(f"Gauge {radius:.2f} m")
        ax.grid(True, alpha=0.3)
        ax.legend(frameon=False)
    axes[-1].set_xlabel("Time (ms)")
    fig.tight_layout()
    fig.savefig(OUT / "overpressure.png", dpi=140)
    plt.close(fig)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    print("generating baseline", flush=True)
    base = generate_case(prefix="JwlActBase", inputs=_inputs())
    base_dir = Path(base["case_dir"])
    phase = (base_dir / "constant" / "phaseProperties").read_text(encoding="utf-8")
    runs = {}
    curves = {}
    for model in MODELS:
        dest = base_dir.parent / f"{base_dir.name}_{model}"
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(base_dir, dest)
        path = dest / "constant" / "phaseProperties"
        path.write_text(_patch(phase, model), encoding="utf-8", newline="\n")
        print("running", model, flush=True)
        t0 = time.perf_counter()
        ran = run_allrun_with_optional_watchdog(
            case_dir=str(dest),
            log_dir=str(OUT),
            prefix=model,
            watchdog=True,
        )
        ran["wall_s_outer"] = time.perf_counter() - t0
        stats = _log_stats(dest)
        rows = _metrics(dest)
        try:
            conserved = _integrate(dest)
        except Exception as exc:
            conserved = {"error": str(exc)}
        radii, times, values = rc._read_ggui_gauge(str(dest), "p")
        curves[model] = (times, values, radii)
        runs[model] = {
            "case_dir": str(dest),
            "returncode": ran["returncode"],
            "wall_s": ran["wall_s"],
            "watchdog": ran["watchdog_triggered"],
            "crashed": ran["crashed"],
            "log": stats,
            "gauges": rows,
            "conserved": conserved,
        }
        print(model, "wall", round(ran["wall_s"], 2), "fatal", stats["fatal"], flush=True)
    _plot(curves)
    (OUT / "comparison.json").write_text(json.dumps(runs, indent=2), encoding="utf-8")
    print("wrote", OUT / "comparison.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
