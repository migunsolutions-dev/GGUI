"""Rebuild plots and ringing metrics from finished flux cases. No new solves."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "validation" / "viper_1d"))
sys.path.insert(0, str(ROOT / "validation" / "jwl_internal"))
sys.path.insert(0, str(ROOT / "validation" / "jwl_flux"))

from viper_compare.extract import as_overpressure
import run_compare as rc
import run_models as jm
import run_flux as rf

OUT = rf.OUT
WORK = rf.BASE.parent
CASES = {
    "Tadmor": WORK / "JwlFlux_Tadmor",
    "Kurganov": WORK / "JwlFlux_Kurganov",
    "HLL": WORK / "JwlFlux_HLL",
    "HLLC": WORK / "JwlFlux_HLLC",
    "AUSM+": WORK / "JwlFlux_AUSMp",
    "AUSM+up": WORK / "JwlFlux_AUSMpup",
}
P_ATM = rf.P_ATM
ARRIVAL = rf.ARRIVAL_PA


def _vectors(path: Path) -> np.ndarray:
    text = path.read_text(encoding="utf-8", errors="replace")
    body = text[text.index("internalField") :]
    header, _, rest = body.partition("(")
    if "nonuniform" not in header:
        nums = header.split("uniform", 1)[1]
        vals = [float(v) for v in nums.replace("(", " ").replace(")", " ").split() if v[:1].isdigit() or v[:1] in "+-"]
        return np.asarray(vals, dtype=float).reshape(1, 3)
    # Stop at the boundaryField semicolon that follows the list close.
    end = rest.rfind(")")
    nums = []
    for token in rest[:end].replace("(", " ").replace(")", " ").split():
        try:
            nums.append(float(token))
        except ValueError:
            continue
    return np.asarray(nums, dtype=float).reshape(-1, 3)


def _nearest_time(case: Path, target: float) -> Path | None:
    best = None
    best_err = None
    for child in case.iterdir():
        if not child.is_dir() or child.name in ("0", "0.orig", "constant", "system"):
            continue
        try:
            err = abs(float(child.name) - target)
        except ValueError:
            continue
        if best_err is None or err < best_err:
            best, best_err = child, err
    return best


def _extrema(y: np.ndarray, threshold: float) -> int:
    count = 0
    for i in range(1, y.size - 1):
        swing = min(abs(y[i] - y[i - 1]), abs(y[i] - y[i + 1]))
        if (y[i] - y[i - 1]) * (y[i + 1] - y[i]) < 0 and swing >= threshold:
            count += 1
    return count


def ringing(times, values) -> dict:
    over = as_overpressure(np.asarray(values, dtype=float), P_ATM)
    t = np.asarray(times, dtype=float)
    hit = np.where(over >= ARRIVAL)[0]
    if hit.size == 0:
        return {}
    start = int(hit[0])
    peak_i = start + int(np.argmax(over[start:]))
    peak = float(over[peak_i])
    later = over[peak_i + 8 : peak_i + 40]
    envelope = float(np.median(later)) if later.size else None
    overshoot = None if not envelope or envelope <= 1 else (peak - envelope) / envelope
    # Wiggles on the decay, after the crest, for 80 µs.
    t0 = float(t[peak_i])
    mask = (t >= t0 + 5e-6) & (t <= t0 + 80e-6)
    seg_t = t[mask]
    seg = over[mask]
    amp = None
    n_ext = 0
    undershoot = None
    if seg.size > 6:
        chord = np.linspace(seg[0], seg[-1], seg.size)
        resid = seg - chord
        amp = float(np.max(resid) - np.min(resid))
        n_ext = _extrema(seg, threshold=0.03 * max(peak, 1.0))
        undershoot = float(np.min(seg) - seg[-1])
    return {
        "overshoot_ratio": None if overshoot is None else float(overshoot),
        "undershoot_below_window_end_pa": undershoot,
        "decay_wiggle_pa": amp,
        "decay_extrema": n_ext,
        "samples_in_window": int(seg.size),
    }


def profile(case: Path) -> dict:
    folder = _nearest_time(case, rf.PROFILE_TIME)
    if folder is None:
        return {}
    p = jm._foam_scalar(folder / "p")
    rho = jm._foam_scalar(folder / "rho")
    alpha = jm._foam_scalar(folder / "alpha.c4")
    vel = _vectors(folder / "U")
    radius = jm._cell_radii(case, p.size)
    order = np.argsort(radius)
    r = radius[order]
    ur = np.sum(vel[order] * r[:, None], axis=1) / np.maximum(r, 1e-12)
    pp, rr, aa = p[order], rho[order], alpha[order]
    # Local front thickness, not the distance from the centre to the global peak.
    width = None
    outer = None
    for i in range(pp.size - 1, 0, -1):
        if pp[i] > 2.0 * P_ATM:
            outer = i
            break
    if outer is not None and outer > 20:
        behind = pp[outer - 20 : outer - 4]
        level = float(np.median(behind))
        if level > 2.0 * P_ATM:
            hi = P_ATM + 0.9 * (level - P_ATM)
            lo = P_ATM + 0.1 * (level - P_ATM)
            r_hi = r_lo = None
            for i in range(outer, max(0, outer - 30), -1):
                if r_hi is None and pp[i] >= hi:
                    r_hi = float(r[i])
                if pp[i] <= lo:
                    r_lo = float(r[i])
                    break
            if r_hi is not None and r_lo is not None:
                width = abs(r_hi - r_lo)
    contact = None
    for i in range(1, aa.size):
        if aa[i - 1] >= 0.5 and aa[i] < 0.5:
            contact = float(r[i])
            break
    inside = (r > 0.03) & (r < (contact - 0.01 if contact else 0.15))
    rho_ext = _extrema(rr[inside], threshold=0.03 * float(np.max(rr[inside]) if np.any(inside) else 1.0))
    shocked = (r > 0.15) & (r < (outer and r[outer] - 0.01 or 0.5))
    vel_ext = _extrema(ur[shocked], threshold=40.0) if outer is not None else 0
    return {
        "time_s": float(folder.name),
        "r": r,
        "p": pp,
        "rho": rr,
        "ur": ur,
        "alpha": aa,
        "shock_rise_width_m": width,
        "contact_radius_m": contact,
        "inner_density_extrema": rho_ext,
        "shocked_velocity_extrema": int(vel_ext),
    }


def main() -> int:
    present = {name: path for name, path in CASES.items() if (path / "log.blastFoam").is_file()}
    curves = {}
    profiles = {}
    summary = {}
    for name, path in present.items():
        stats = jm._log_stats(path)
        if stats.get("fatal"):
            summary[name] = {"fatal": True, "tail": rf._fatal_tail(path)[:400]}
            continue
        radii, times, values = rc._read_ggui_gauge(str(path), "p")
        curves[name] = (times, values, radii)
        rows = []
        for radius in rf.GAUGES:
            index = int(np.argmin(np.abs(np.asarray(radii) - radius)))
            series = values[:, index]
            duration, note = rc._positive_duration(times, series, P_ATM)
            from viper_compare.extract import arrival_time, derived_positive_impulse, peak_overpressure
            peak, _ = peak_overpressure(times, series, P_ATM)
            rows.append(
                {
                    "radius_m": radius,
                    "arrival_s": arrival_time(times, series, P_ATM, ARRIVAL),
                    "peak_pa": peak,
                    "impulse_pas": derived_positive_impulse(times, series, P_ATM),
                    "duration_s": duration,
                    "duration_note": note,
                    **ringing(times, series),
                }
            )
        prof = profile(path)
        profiles[name] = prof
        summary[name] = {
            "solver_s": stats.get("solver_execution_s"),
            "min_deltaT_s": stats.get("min_deltaT_s"),
            "min_p_pa": stats.get("min_p_pa"),
            "n_steps": stats.get("n_steps"),
            "warnings": stats.get("warnings"),
            "gauges": rows,
            "shock_rise_width_m": prof.get("shock_rise_width_m"),
            "contact_radius_m": prof.get("contact_radius_m"),
            "inner_density_extrema": prof.get("inner_density_extrema"),
            "shocked_velocity_extrema": prof.get("shocked_velocity_extrema"),
            "profile_time_s": prof.get("time_s"),
            "conserved": jm._integrate(path),
        }
        print(name, "solver", stats.get("solver_execution_s"), "width", prof.get("shock_rise_width_m"), "contact", prof.get("contact_radius_m"), flush=True)
    rf._plot_gauges({k: curves[k] for k in curves})
    rf._plot_profiles({k: profiles[k] for k in profiles if "r" in profiles[k]})
    # JSON without the long arrays
    slim = json.loads(json.dumps(summary, default=lambda o: None))
    (OUT / "metrics.json").write_text(json.dumps(slim, indent=2), encoding="utf-8")
    print("wrote", OUT / "metrics.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
