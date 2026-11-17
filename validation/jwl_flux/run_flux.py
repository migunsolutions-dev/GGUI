"""Compare blastFoam multiphase flux schemes on one 1D JWL case.

pressureBased and the TNT setup stay fixed. Only fvSchemes fluxScheme changes.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "validation" / "viper_1d"))
sys.path.insert(0, str(ROOT / "validation" / "jwl_internal"))

from viper_compare.extract import (
    arrival_time,
    as_overpressure,
    derived_positive_impulse,
    peak_overpressure,
)
from viper_compare.ggui_run import run_allrun_with_optional_watchdog
import run_compare as rc
import run_models as jm

OUT = Path(__file__).resolve().parent / "results"
BASE = Path(
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work"
    r"\JwlActBase_20261003_143646"
)
P_ATM = 101325.0
ARRIVAL_PA = 8000.0
GAUGES = (0.25, 0.50, 0.75)
PROFILE_TIME = 0.00025
# Registered on fluxScheme::NewMulti. HLLCP is single-phase only.
# Roe's multiphase registration is commented out in RoeFluxScheme.C.
SCHEMES = ("Tadmor", "Kurganov", "HLL", "HLLC", "AUSMPlus", "AUSMPlusUp")
SKIPPED = {
    "HLLCP": "Registered only on the singlePhase flux table. This JWL case uses twoPhaseCompressibleSystem::NewMulti.",
    "Roe": "Multiphase registration is commented out in RoeFluxScheme.C. NewMulti will not construct it.",
}


def _prepare(dest: Path, scheme: str) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(BASE, dest)
    schemes = dest / "system" / "fvSchemes"
    text = schemes.read_text(encoding="utf-8")
    text = text.replace("fluxScheme      Tadmor;", f"fluxScheme      {scheme};", 1)
    schemes.write_text(text, encoding="utf-8", newline="\n")
    control = dest / "system" / "controlDict"
    cd = control.read_text(encoding="utf-8")
    cd = cd.replace("writeInterval   0.005;", f"writeInterval   {PROFILE_TIME:.8g};", 1)
    cd = cd.replace("purgeWrite      1;", "purgeWrite      0;", 1)
    control.write_text(cd, encoding="utf-8", newline="\n")


def _foam_vectors_field(path: Path) -> np.ndarray:
    text = path.read_text(encoding="utf-8", errors="replace")
    body = text[text.index("internalField") :]
    if "nonuniform" not in body.split(";", 1)[0]:
        nums = re.search(r"uniform\s+\(([^)]*)\)", body).group(1)
        return np.asarray([float(v) for v in nums.split()], dtype=float)[None, :]
    start = body.index("(")
    end = body.index(")", start)
    nums = re.findall(r"[-+0-9.eE]+", body[start + 1 : end])
    return np.asarray(nums, dtype=float).reshape(-1, 3)


def _profile(case: Path) -> dict:
    target = case / f"{PROFILE_TIME:.6g}"
    if not (target / "p").is_file():
        # OpenFOAM may print a slightly different directory name.
        best = None
        best_err = None
        for child in case.iterdir():
            if not child.is_dir():
                continue
            try:
                err = abs(float(child.name) - PROFILE_TIME)
            except ValueError:
                continue
            if best_err is None or err < best_err:
                best, best_err = child, err
        target = best
    if target is None or not (target / "p").is_file():
        return {}
    p = jm._foam_scalar(target / "p")
    rho = jm._foam_scalar(target / "rho")
    alpha = jm._foam_scalar(target / "alpha.c4")
    vel = _foam_vectors_field(target / "U")
    radius = jm._cell_radii(case, p.size)
    order = np.argsort(radius)
    r = radius[order]
    u = vel[order]
    ur = np.sum(u * r[:, None], axis=1) / np.maximum(r, 1e-12)
    pp = p[order]
    rr = rho[order]
    aa = alpha[order]
    # Outer shock thickness: 10% to 90% of the peak rise, scanned from the outside.
    over = pp - P_ATM
    peak = float(np.max(over))
    shock_width = None
    if peak > ARRIVAL_PA:
        hi = P_ATM + 0.9 * peak
        lo = P_ATM + 0.1 * peak
        r_hi = r_lo = None
        for i in range(pp.size - 1, -1, -1):
            if r_hi is None and pp[i] >= hi:
                r_hi = float(r[i])
            if r_hi is not None and pp[i] <= lo:
                r_lo = float(r[i])
                break
        if r_hi is not None and r_lo is not None:
            shock_width = abs(r_hi - r_lo)
    # Contact: alpha crossing 0.5, then density extrema between 2 cm and the contact.
    contact = None
    for i in range(1, aa.size):
        if aa[i - 1] >= 0.5 and aa[i] < 0.5:
            contact = float(r[i])
            break
    band = (r > 0.02) & (r < (contact if contact else 0.2))
    rho_extrema = _extrema(rr[band], threshold=0.02 * max(float(np.max(rr[band])) if np.any(band) else 1.0, 1.0))
    return {
        "time_s": float(target.name),
        "r": r,
        "p": pp,
        "rho": rr,
        "ur": ur,
        "alpha": aa,
        "shock_rise_width_m": shock_width,
        "contact_radius_m": contact,
        "contact_density_extrema": rho_extrema,
    }


def _extrema(series: np.ndarray, threshold: float) -> int:
    y = np.asarray(series, dtype=float)
    if y.size < 3:
        return 0
    count = 0
    for i in range(1, y.size - 1):
        if (y[i] - y[i - 1]) * (y[i + 1] - y[i]) < 0 and abs(y[i] - y[i - 1]) >= threshold:
            count += 1
    return count


def _ringing(times, values) -> dict:
    over = as_overpressure(values, P_ATM)
    t = np.asarray(times, dtype=float)
    hit = np.where(over >= ARRIVAL_PA)[0]
    empty = {
        "overshoot_ratio": None,
        "undershoot_pa": None,
        "post_window_amp_pa": None,
        "post_window_extrema": 0,
    }
    if hit.size == 0:
        return empty
    start = int(hit[0])
    peak_i = start + int(np.argmax(over[start:]))
    after = over[peak_i : peak_i + 40]
    baseline = float(np.median(after[10:])) if after.size > 15 else None
    ratio = None
    if baseline and baseline > 1.0:
        ratio = float((over[peak_i] - baseline) / baseline)
    t_peak = float(t[peak_i])
    window = (t >= t_peak) & (t <= t_peak + 50e-6)
    undershoot = None
    if np.count_nonzero(window) > 3:
        seg = over[window]
        end = float(seg[-1])
        undershoot = float(np.min(seg) - end)
    post = (t >= float(t[start]) + 5e-6) & (t <= float(t[start]) + 80e-6)
    amp = None
    n_ext = 0
    if np.count_nonzero(post) > 5:
        seg = over[post]
        # Remove a straight decay so the amplitude is the wiggle, not the slope.
        chord = np.linspace(seg[0], seg[-1], seg.size)
        resid = seg - chord
        amp = float(np.max(resid) - np.min(resid))
        n_ext = _extrema(seg, threshold=0.05 * max(float(over[peak_i]), 1.0))
    return {
        "overshoot_ratio": ratio,
        "undershoot_pa": undershoot,
        "post_window_amp_pa": amp,
        "post_window_extrema": n_ext,
    }


def _gauge_rows(case: Path) -> list:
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
                **_ringing(times, series),
            }
        )
    return rows


def _plot_gauges(curves: dict) -> None:
    fig, axes = plt.subplots(len(GAUGES), 1, figsize=(8.6, 7.6), sharex=False)
    cmap = plt.get_cmap("tab10")
    for ax, radius in zip(axes, GAUGES):
        for i, (name, (times, values, probe_radii)) in enumerate(curves.items()):
            if not probe_radii:
                continue
            index = int(np.argmin(np.abs(np.asarray(probe_radii) - radius)))
            over = as_overpressure(values[:, index], P_ATM) / 1e6
            ax.plot(np.asarray(times) * 1e3, over, label=name, color=cmap(i), lw=1.15)
        ax.set_ylabel("Overpressure (MPa)")
        ax.set_title(f"Gauge {radius:.2f} m")
        ax.grid(True, alpha=0.3)
        ax.legend(frameon=False, ncol=3, fontsize=8)
    axes[-1].set_xlabel("Time (ms)")
    fig.tight_layout()
    fig.savefig(OUT / "overpressure.png", dpi=140)
    plt.close(fig)


def _plot_profiles(profiles: dict) -> None:
    fields = (
        ("p", "Pressure (MPa)", lambda y: y / 1e6),
        ("rho", "Density (kg/m3)", lambda y: y),
        ("ur", "Radial velocity (m/s)", lambda y: y),
        ("alpha", "alpha.c4", lambda y: y),
    )
    fig, axes = plt.subplots(len(fields), 1, figsize=(8.6, 9.2), sharex=True)
    cmap = plt.get_cmap("tab10")
    for ax, (key, label, scale) in zip(axes, fields):
        for i, (name, prof) in enumerate(profiles.items()):
            if not prof or key not in prof:
                continue
            ax.plot(prof["r"], scale(prof[key]), label=name, color=cmap(i), lw=1.1)
        ax.set_ylabel(label)
        ax.grid(True, alpha=0.3)
        ax.set_xlim(0.0, 1.0)
    axes[0].legend(frameon=False, ncol=3, fontsize=8)
    axes[0].set_title(f"Radial profiles at {PROFILE_TIME * 1e3:.2f} ms")
    axes[-1].set_xlabel("Radius (m)")
    fig.tight_layout()
    fig.savefig(OUT / "profiles.png", dpi=140)
    plt.close(fig)


def _fatal_tail(case: Path) -> str:
    path = case / "log.blastFoam"
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8", errors="replace")
    idx = text.rfind("FOAM FATAL")
    if idx < 0:
        return ""
    return text[idx : idx + 500]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    runs = {}
    curves = {}
    profiles = {}
    for scheme in SCHEMES:
        dest = BASE.parent / f"JwlFlux_{scheme}"
        print("running", scheme, flush=True)
        _prepare(dest, scheme)
        t0 = time.perf_counter()
        try:
            ran = run_allrun_with_optional_watchdog(
                case_dir=str(dest),
                log_dir=str(OUT),
                prefix=scheme,
                watchdog=True,
            )
        except Exception as exc:
            ran = {"returncode": 1, "wall_s": time.perf_counter() - t0, "watchdog_triggered": False, "crashed": True, "error": str(exc)}
        try:
            stats = jm._log_stats(dest)
        except Exception as exc:
            stats = {"error": str(exc)}
        fatal = bool(stats.get("fatal")) or bool(ran.get("crashed"))
        rows = []
        prof = {}
        if not fatal:
            try:
                rows = _gauge_rows(dest)
                radii, times, values = rc._read_ggui_gauge(str(dest), "p")
                curves[scheme] = (times, values, radii)
            except Exception:
                rows = [{"error": traceback.format_exc(limit=2)}]
            try:
                prof = _profile(dest)
                profiles[scheme] = {k: prof[k] for k in ("r", "p", "rho", "ur", "alpha")}
                profiles[scheme]["time_s"] = prof.get("time_s")
            except Exception:
                prof = {"error": traceback.format_exc(limit=2)}
        try:
            conserved = jm._integrate(dest) if not fatal else {}
        except Exception as exc:
            conserved = {"error": str(exc)}
        # Drop large arrays from the saved profile summary.
        summary = {k: prof[k] for k in prof if k not in ("r", "p", "rho", "ur", "alpha")}
        runs[scheme] = {
            "case_dir": str(dest),
            "returncode": ran.get("returncode"),
            "wall_s": ran.get("wall_s"),
            "watchdog": ran.get("watchdog_triggered"),
            "crashed": fatal,
            "fatal_tail": _fatal_tail(dest) if fatal else "",
            "log": stats,
            "gauges": rows,
            "profile": summary,
            "conserved": conserved,
        }
        print(scheme, "wall", round(float(ran.get("wall_s") or 0), 2), "fatal", fatal, flush=True)
    if curves:
        _plot_gauges(curves)
    if profiles:
        _plot_profiles(profiles)
    payload = {"skipped": SKIPPED, "runs": runs}
    (OUT / "comparison.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("wrote", OUT / "comparison.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
