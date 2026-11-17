"""Ideal-Gas and JWL 1D->2D remap regression on the existing RK2SSP handoffs."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(r"C:\Users\migun\Desktop\GGUI")
sys.path.insert(0, str(ROOT))

from axisymmetric_2d import FIXED_MESH, REMAP_SOURCE, validate_case_inputs_2d
from dataclasses import replace
from ig_source_state import specific_gas_constant
from models_2d import CaseInputs2D, MappingSource2D, ProbePoint2D
from remap_snapshot_1d import (
    declared_remap_radius_m,
    resolve_remap_source,
    write_snapshot_after_run,
)
from completion_1d import read_completion_record
from viper_compare.ggui_run import generate_case, run_allrun_with_optional_watchdog

WORK = Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work")
OUT = ROOT / "validation" / "rk2ssp_remap" / "results"
SOURCES = {
    "IG": WORK / "RkReg_IG_RK2SSP_20261003_154911",
    "JWL": WORK / "RkReg_JWL_RK2SSP_20261003_154945",
}


def _foam_scalar(path: Path) -> np.ndarray:
    text = path.read_text(encoding="utf-8", errors="replace")
    start = text.find("internalField")
    body = text[start:]
    if "uniform" in body[:40] and "nonuniform" not in body[:40]:
        token = body.split("uniform", 1)[1].split(";", 1)[0].strip()
        return np.array([float(token)])
    lb, rb = body.find("("), body.rfind(")")
    return np.array([float(tok) for tok in body[lb + 1 : rb].split()])


def _foam_vectors(path: Path) -> np.ndarray:
    import re
    text = path.read_text(encoding="utf-8", errors="replace")
    start = text.find("internalField")
    body = text[start:text.find("boundaryField", start)]
    rows = [
        [float(a), float(b), float(c)]
        for a, b, c in re.findall(
            r"\(\s*([eE0-9.+\-]+)\s+([eE0-9.+\-]+)\s+([eE0-9.+\-]+)\s*\)",
            body,
        )
    ]
    return np.array(rows, dtype=float)


def _centres(case: Path) -> np.ndarray:
    return _foam_vectors(case / "0" / "C")


def _compare(case: Path, source: Path, hob: float, r_map: float) -> dict:
    resolved = resolve_remap_source(str(source))
    prof = resolved.profile
    order = np.argsort(prof["r"])
    r1 = prof["r"][order]
    centres = _centres(case)
    r_src = np.hypot(centres[:, 0], centres[:, 1] - hob)
    inside = r_src <= (r_map - 0.02)
    outside = r_src > (r_map + 0.02)
    p = _foam_scalar(case / "0" / "p")
    t = _foam_scalar(case / "0" / "T")
    u = _foam_vectors(case / "0" / "U")
    rho_name = "rho" if (case / "0" / "rho").is_file() else "rho.air"
    rho = _foam_scalar(case / "0" / rho_name)
    u_rad = np.zeros(len(r_src))
    ok = r_src > 1e-8
    u_rad[ok] = (u[ok, 0] * centres[ok, 0] + u[ok, 1] * (centres[ok, 1] - hob)) / r_src[ok]
    report = {"density_field": rho_name, "n_inside": int(inside.sum()), "n_outside": int(outside.sum())}
    one_d = {
        "p": prof["p"],
        "T": prof["T"],
        "U_mag": prof["U_mag"],
        "rho": prof["rho"] if "rho" in prof else None,
    }
    two_d = {"p": p, "T": t, "U_mag": u_rad, "rho": rho}
    for name in ("p", "T", "U_mag", "rho"):
        ref = one_d[name]
        if ref is None:
            continue
        sampled = np.interp(r_src[inside], r1, ref[order])
        err = two_d[name][inside] - sampled
        report[name] = {
            "rms": float(np.sqrt(np.mean(err ** 2))),
            "max_abs": float(np.max(np.abs(err))),
        }
    gas_r = specific_gas_constant()
    thermo = t - p / (rho * gas_r)
    report["thermo_T_minus_p_over_rhoR"] = {
        "max_abs": float(np.max(np.abs(thermo))),
        "rms": float(np.sqrt(np.mean(thermo ** 2))),
    }
    report["outside_p_max"] = float(np.max(p[outside])) if outside.any() else None
    report["outside_p_min"] = float(np.min(p[outside])) if outside.any() else None
    report["outside_u_max"] = float(np.max(np.linalg.norm(u[outside], axis=1))) if outside.any() else None
    report["outside_rho_max"] = float(np.max(rho[outside])) if outside.any() else None
    report["outside_rho_min"] = float(np.min(rho[outside])) if outside.any() else None
    report["min_rho"] = float(np.min(rho))
    report["finite"] = bool(np.all(np.isfinite(p)) and np.all(np.isfinite(rho)) and np.all(np.isfinite(u)) and np.all(np.isfinite(t)))
    return report


def _generate_2d(source: Path, prefix: str) -> Path:
    radius = float(declared_remap_radius_m(str(source)))
    inputs = replace(
        CaseInputs2D(),
        initialization_source=REMAP_SOURCE,
        mesh_mode=FIXED_MESH,
        radius=1.2,
        height=1.2,
        cell_size=0.05,
        end_time_s=2.0e-5,
        cores=1,
        height_of_burst=0.6,
        probes=(ProbePoint2D("G", 0.4, 0.6),),
        mapping=MappingSource2D(case_path=str(source), time_mode="latest", mapped_radius=radius),
    )
    errors = list(validate_case_inputs_2d(inputs).errors)
    if errors:
        raise RuntimeError(errors)
    made = generate_case(prefix=prefix, inputs=inputs)
    return Path(made["case_dir"])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    report = {}
    for label, source in SOURCES.items():
        record = read_completion_record(str(source))
        message = write_snapshot_after_run(str(source), record)
        resolved = resolve_remap_source(str(source))
        print(label, message, resolved.ok, list(resolved.field_names), flush=True)
        dest = _generate_2d(source, f"IgRemap_{label}")
        phase = (dest / "constant" / "phaseProperties").read_text(encoding="utf-8")
        ran = run_allrun_with_optional_watchdog(
            case_dir=str(dest), log_dir=str(OUT), prefix=dest.name, watchdog=False
        )
        log = dest / "log.blastFoam"
        text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
        row = {
            "snapshot": message,
            "resolved": resolved.ok,
            "fields": list(resolved.field_names),
            "case": str(dest),
            "returncode": ran["returncode"],
            "wall_s": ran["wall_s"],
            "fatal": "FOAM FATAL" in text,
            "has_phases": "phases" in phase,
            "has_activation": "activationModel" in phase,
            "has_E0": "E0" in phase,
            "has_alpha_file": (dest / "0" / "alpha.c4").is_file(),
        }
        if ran["returncode"] == 0 and not row["fatal"]:
            row["transfer"] = _compare(dest, source, 0.6, float(declared_remap_radius_m(str(source))))
            if label == "JWL" and (dest / "0" / "alpha.c4").is_file():
                alpha = _foam_scalar(dest / "0" / "alpha.c4")
                air = _foam_scalar(dest / "0" / "rho.air")
                row["alpha_max"] = float(np.max(alpha))
                row["rho_air_max"] = float(np.max(air))
                row["rho_air_min"] = float(np.min(air))
        report[label] = row
        print(label, "rc", ran["returncode"], "fatal", row["fatal"], flush=True)
    path = OUT / "ig_remap_regression.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("WROTE", path, flush=True)


if __name__ == "__main__":
    main()
