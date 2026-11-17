"""Direct 2D vs remapped 2D: field stats and first-step logs. Read-only."""
from __future__ import annotations

import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from remap_fields_2d import _parse_internal_field, charge_center_xyz, source_radius_rz

DIRECT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_viperDirect_20260904_223645"
REMAP = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_viperHandoff_20260904_225225"
SRC1D = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_1D_viperHandoff_20260904_225205"
HOB = 1.0
OUT = r"C:\VIPER_COMPARE\20260904_222616\report\direct_vs_remap_diag.json"


def load(path, vector=False):
    arr, default = _parse_internal_field(path, is_vector=vector)
    if arr is None:
        return None, default
    return np.asarray(arr, dtype=float), default


def stats(name, arr, *, invalid_neg=False, near_zero=None):
    if arr is None:
        return {"name": name, "missing": True}
    a = np.asarray(arr, dtype=float)
    if a.ndim > 1:
        mag = np.linalg.norm(a, axis=1)
        return {
            "name": name,
            "n": int(a.shape[0]),
            "min": float(np.nanmin(a)),
            "max": float(np.nanmax(a)),
            "min_mag": float(np.nanmin(mag)),
            "max_mag": float(np.nanmax(mag)),
            "nan": int(np.isnan(a).sum()),
            "inf": int(np.isinf(a).sum()),
            "imin": [int(x) for x in np.unravel_index(int(np.nanargmin(a)), a.shape)],
            "imax": [int(x) for x in np.unravel_index(int(np.nanargmax(a)), a.shape)],
        }
    out = {
        "name": name,
        "n": int(a.size),
        "min": float(np.nanmin(a)) if a.size else None,
        "max": float(np.nanmax(a)) if a.size else None,
        "mean": float(np.nanmean(a)) if a.size else None,
        "nan": int(np.isnan(a).sum()),
        "inf": int(np.isinf(a).sum()),
        "neg": int((a < 0).sum()),
        "zero": int((a == 0).sum()),
        "imin": int(np.nanargmin(a)) if a.size else None,
        "imax": int(np.nanargmax(a)) if a.size else None,
    }
    if invalid_neg:
        out["invalid_neg"] = int((a < 0).sum())
    if near_zero is not None:
        out["near_zero"] = int((np.abs(a) < near_zero).sum())
    return out


def fields_in(case, sub="0"):
    d = os.path.join(case, sub)
    if not os.path.isdir(d):
        return []
    return sorted(
        n
        for n in os.listdir(d)
        if os.path.isfile(os.path.join(d, n)) and not n.startswith(".")
    )


def case_field_report(case, sub="0"):
    names = fields_in(case, sub)
    report = {"dir": os.path.join(case, sub), "fields": names, "stats": []}
    loaded = {}
    for name in names:
        path = os.path.join(case, sub, name)
        vec = name in ("U", "C") or name.startswith("C")
        arr, default = load(path, vector=name == "U")
        if name == "U":
            report["stats"].append(stats(name, arr))
            loaded[name] = arr
            continue
        if arr is None:
            report["stats"].append({"name": name, "uniform": default})
            loaded[name] = default
            continue
        nz = 1e-6 if name.startswith("rho") else None
        report["stats"].append(
            stats(name, arr, invalid_neg=name.startswith("rho") or name == "T", near_zero=nz)
        )
        loaded[name] = arr
    p = loaded.get("p")
    ta = loaded.get("T")
    ra = loaded.get("rho.air")
    rc = loaded.get("rho.c4")
    al = loaded.get("alpha.c4")
    if isinstance(ra, np.ndarray) and isinstance(rc, np.ndarray) and isinstance(al, np.ndarray):
        mix = np.asarray(al) * np.asarray(rc) + (1.0 - np.asarray(al)) * np.asarray(ra)
        report["mixture_rho"] = stats("rho_mix", mix, invalid_neg=True, near_zero=1e-4)
        report["alpha_out_of_range"] = int(((al < -1e-12) | (al > 1 + 1e-12)).sum())
        report["alpha_sum_not_01"] = {
            "alpha.c4_min": float(np.min(al)),
            "alpha.c4_max": float(np.max(al)),
        }
    if isinstance(p, np.ndarray) and isinstance(ra, np.ndarray):
        # ideal-gas-like T from remapped p and rho.air (diagnostic only)
        R = 287.058
        with np.errstate(divide="ignore", invalid="ignore"):
            t_ig = np.where(ra > 0, p / (ra * R), np.nan)
        report["ideal_gas_T_from_p_rhoair"] = stats("T_ig", t_ig)
        if isinstance(ta, np.ndarray):
            report["T_vs_ideal_gas_max_abs"] = float(np.nanmax(np.abs(t_ig - ta)))
    return report, loaded


def centres(case):
    for cand in (
        os.path.join(case, "0", "C"),
        os.path.join(case, "0.orig", "C"),
    ):
        if os.path.isfile(cand):
            arr, _ = load(cand, vector=True)
            return arr
    return None


def main():
    payload = {
        "direct_0_fields": fields_in(DIRECT, "0"),
        "remap_0_fields": fields_in(REMAP, "0"),
        "remap_0orig_fields": fields_in(REMAP, "0.orig"),
        "direct_0orig_fields": fields_in(DIRECT, "0.orig"),
    }
    drep, dload = case_field_report(DIRECT, "0")
    rrep, rload = case_field_report(REMAP, "0")
    payload["direct"] = drep
    payload["remap"] = rrep
    if os.path.isdir(os.path.join(REMAP, "0.orig")):
        payload["remap_0orig"], _ = case_field_report(REMAP, "0.orig")

    c = centres(REMAP)
    if c is not None and isinstance(rload.get("p"), np.ndarray):
        r = c[:, 0]
        z = c[:, 1]
        rsrc = source_radius_rz(r, z, HOB)
        payload["geom"] = {
            "n": int(c.shape[0]),
            "r_min": float(r.min()),
            "r_max": float(r.max()),
            "z_min": float(z.min()),
            "z_max": float(z.max()),
            "charge_center": list(charge_center_xyz(HOB)),
            "rsrc_min": float(rsrc.min()),
            "rsrc_max": float(rsrc.max()),
            "neg_r": int((r < -1e-15).sum()),
            "neg_z": int((z < -1e-15).sum()),
        }
        al = rload.get("alpha.c4")
        ra = rload.get("rho.air")
        rc = rload.get("rho.c4")
        p = rload.get("p")
        if isinstance(al, np.ndarray) and isinstance(ra, np.ndarray) and isinstance(rc, np.ndarray):
            mix = al * rc + (1.0 - al) * ra
            tiny = mix < 1e-4
            payload["remap_tiny_mix"] = {
                "count": int(tiny.sum()),
                "rsrc_of_tiny_min": float(rsrc[tiny].min()) if tiny.any() else None,
                "rsrc_of_tiny_max": float(rsrc[tiny].max()) if tiny.any() else None,
                "p_of_tiny_max": float(p[tiny].max()) if tiny.any() and isinstance(p, np.ndarray) else None,
            }
        u = rload.get("U")
        if isinstance(u, np.ndarray):
            er = r
            ez = z - HOB
            rsafe = np.maximum(rsrc, 1e-20)
            exp_dir = np.column_stack((er / rsafe, ez / rsafe, np.zeros_like(rsafe)))
            umag = np.linalg.norm(u, axis=1)
            udir = np.divide(u, umag[:, None], out=np.zeros_like(u), where=umag[:, None] > 1e-12)
            dot = np.sum(udir * exp_dir, axis=1)
            payload["U_transform"] = {
                "max_mag": float(umag.max()),
                "min_dot_where_moving": float(dot[umag > 1.0].min()) if np.any(umag > 1.0) else None,
                "mean_dot_where_moving": float(dot[umag > 1.0].mean()) if np.any(umag > 1.0) else None,
                "axis_cells_r_lt_dx": int((r < 0.01).sum()),
                "uz_max": float(np.abs(u[:, 2]).max()),
            }

    # 1D snapshot / latest profile
    from remap_snapshot_1d import load_profile_for_remap

    snap, err = load_profile_for_remap(SRC1D)
    payload["source_1d_err"] = err
    if snap:
        srep = {}
        for k, v in snap.items():
            a = np.asarray(v, dtype=float)
            srep[k] = {
                "n": int(a.size),
                "min": float(np.min(a)),
                "max": float(np.max(a)),
                "near_zero_1e-4": int((np.abs(a) < 1e-4).sum()) if a.ndim == 1 else None,
            }
        payload["source_1d"] = srep

    print(json.dumps(payload, indent=2, default=str))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)


if __name__ == "__main__":
    main()
