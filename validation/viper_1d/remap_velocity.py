"""Identify VIPER's 1D remap velocity and compare it with GGUI at the same time."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_compare as rc
from models import RUN_MODE_REFLECT, SOURCE_MODEL_IG, CaseInputs1D
from viper_compare.ggui_run import generate_case, run_allrun_with_optional_watchdog

GAMMA = 1.4
P_ATM = 101325.0
RHO_AMB = 1.2250101555246058
E_CHARGE = 4.52e6
MASS = 1.0
V_CHARGE = 0.000625
VIPER_REMAP = rc.CASES / "ig_1kg_remap" / "viper" / "remap1d.vip"
OUT = rc.RESULTS / "remap_velocity.json"
PLOT = rc.PLOTS / "remap_velocity_same_time.png"


def sphere_volume(radius: float) -> float:
    return 4.0 / 3.0 * math.pi * radius ** 3


def shell_volumes(radius: np.ndarray, r_outer: float) -> np.ndarray:
    """Full-sphere shell volumes from sorted cell centres."""
    r = np.asarray(radius, dtype=float)
    faces = np.empty(r.size + 1)
    faces[0] = 0.0
    faces[1:-1] = 0.5 * (r[:-1] + r[1:])
    faces[-1] = max(float(r_outer), float(r[-1]))
    # Keep faces monotonic if a centre lies past the nominal outer radius.
    faces = np.maximum.accumulate(faces)
    return sphere_volume(1.0) * (faces[1:] ** 3 - faces[:-1] ** 3)


def load_viper():
    import h5py

    with h5py.File(VIPER_REMAP, "r") as handle:
        group = handle["vipermodel"]
        ncx = int(group["ncx1d"][()][0])
        dx = float(group["cellsize_od"][()][0])
        rho = np.asarray(group["r1d_UA"][()], dtype=float)[2 : 2 + ncx]
        ub = np.asarray(group["r1d_UB"][()], dtype=float)[2 : 2 + ncx]
        uc = np.asarray(group["r1d_UC"][()], dtype=float)[2 : 2 + ncx]
        meta = {
            "t_s": float(group["tt_1d"][()][0]),
            "domain_m": float(group["domain_radius_od"][()][0]),
            "dx_m": dx,
            "mass_kg": float(group["charge_mass_od"][()][0]),
            "energy_j_kg": float(group["charge_energy_od"][()][0]),
            "rho_charge": float(group["charge_density_od"][()][0]),
        }
    radius = (np.arange(ncx) + 0.5) * dx
    return meta, radius, rho, ub, uc


def conserved(radius, rho, momentum_density, energy_density, r_outer):
    dvol = shell_volumes(radius, r_outer)
    return {
        "mass_kg": float(np.sum(rho * dvol)),
        "radial_momentum_kg_m_s": float(np.sum(momentum_density * dvol)),
        "energy_j": float(np.sum(energy_density * dvol)),
    }


def expected(r_outer: float) -> dict:
    volume = sphere_volume(r_outer)
    ambient_energy = P_ATM / (GAMMA - 1.0) * volume
    # Charge gas replaces the air that occupied the charge volume.
    displaced = P_ATM / (GAMMA - 1.0) * V_CHARGE
    return {
        "mass_kg": RHO_AMB * volume + MASS * (1.0 - RHO_AMB / 1600.0),
        "energy_j": ambient_energy - displaced + MASS * E_CHARGE,
        "volume_m3": volume,
    }


def shock_index(radius, rho):
    # First cell from the outside that is still essentially ambient.
    amb = np.where(rho < 1.05 * RHO_AMB)[0]
    if amb.size == 0:
        return int(np.argmax(rho))
    return int(amb[0] - 1)


def cell_centres(case_dir: str) -> np.ndarray:
    mesh = Path(case_dir) / "constant" / "polyMesh"
    points = rc._read_points(mesh)
    faces = rc._read_faces(mesh)
    owner = rc._read_labels(mesh / "owner")
    neighbour = rc._read_labels(mesh / "neighbour")
    n_cells = int(owner.max()) + 1
    buckets = [[] for _ in range(n_cells)]
    for face_i, ids in enumerate(faces):
        buckets[int(owner[face_i])].extend(ids)
        if face_i < neighbour.size:
            buckets[int(neighbour[face_i])].extend(ids)
    centres = np.zeros((n_cells, 3))
    for i, ids in enumerate(buckets):
        centres[i] = points[list(set(ids))].mean(axis=0)
    return centres


def latest_time(case_dir: str) -> Path:
    best = None
    best_t = -1.0
    for child in Path(case_dir).iterdir():
        if not child.is_dir():
            continue
        try:
            t = float(child.name)
        except ValueError:
            continue
        if t >= best_t:
            best_t = t
            best = child
    if best is None:
        raise RuntimeError(f"no time directory in {case_dir}")
    return best


def load_ggui(case_dir: str):
    time_dir = latest_time(case_dir)
    centres = cell_centres(case_dir)
    radius = np.linalg.norm(centres, axis=1)
    rho = rc._read_scalar_field(time_dir / "rho")
    p = rc._read_scalar_field(time_dir / "p")
    energy = rc._read_scalar_field(time_dir / "rhoE")
    # Vectors
    def vectors(path):
        text = path.read_text(encoding="utf-8", errors="replace")
        import re
        match = re.search(r"internalField\s+nonuniform\s+List<vector>\s*(\d+)\s*\(", text)
        count = int(match.group(1))
        vals = [float(v) for v in re.findall(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", text[match.end() :])]
        return np.asarray(vals[: 3 * count], dtype=float).reshape(count, 3)

    velocity = vectors(time_dir / "U")
    momentum = vectors(time_dir / "rhoU")
    rhat = centres / np.maximum(radius[:, None], 1e-12)
    order = np.argsort(radius)
    return {
        "t_s": float(time_dir.name),
        "r": radius[order],
        "rho": rho[order],
        "p": p[order],
        "rhoE": energy[order],
        "u": np.sum(velocity * rhat, axis=1)[order],
        "rhoU": np.sum(momentum * rhat, axis=1)[order],
    }


def run_ggui_at(t_end: float) -> str:
    params = rc._params("1")
    inputs = CaseInputs1D(
        radius=1.0,
        cell_size=float(params["cellsize_od"]),
        p_atm=float(params["atmosp_od"]),
        t_atm=float(params["atmost_od"]),
        mass_kg=float(params["charge_mass_od"]),
        rho_charge=float(params["charge_density_od"]),
        energy_j_per_kg=float(params["charge_energy_od"]),
        material_props=rc._material(params),
        max_cfl=float(params["cfl_od"]),
        end_time_s=float(t_end),
        write_interval_s=0.0,
        n_probes=4,
        probe_write_interval_steps=50,
        right_boundary="reflect",
        probe_fields=("p",),
        enable_impulse=False,
        gauge_locations=((0.25, "G0.25"), (0.50, "G0.50"), (0.75, "G0.75")),
        material_name="Custom",
        stop_mode=RUN_MODE_REFLECT,
        stop_radius_m=1.0,
        remap_for_2d=False,
        source_model=SOURCE_MODEL_IG,
    )
    print(f"GGUI matched time {t_end:.8f} s", flush=True)
    generated = generate_case(prefix="ViperCmp_remap_sametime", inputs=inputs)
    ran = run_allrun_with_optional_watchdog(
        case_dir=generated["case_dir"],
        log_dir=str(rc.CASES / "remap_sametime" / "ggui_log"),
        prefix="remap_sametime",
        watchdog=False,
    )
    print(f"  return={ran['returncode']} wall={ran['wall_s']:.1f}s", flush=True)
    if ran["returncode"] != 0 or ran.get("crashed"):
        raise RuntimeError(f"matched-time GGUI run failed: {ran}")
    return generated["case_dir"]


def interp(src_r, src_v, dst_r):
    mask = (dst_r >= src_r[0]) & (dst_r <= src_r[-1])
    out = np.full(dst_r.shape, np.nan)
    out[mask] = np.interp(dst_r[mask], src_r, src_v)
    return out


def main():
    meta, vr, vrho, vub, vuc = load_viper()
    r_outer = meta["domain_m"]
    iex = shock_index(vr, vrho)
    # Two candidate readings of (UB, UC).
    as_velocity = {
        "u": vub,
        "momentum": vrho * vub,
        "energy": vuc + 0.5 * vrho * vub ** 2,  # UC internal, UB velocity
        "label": "UB=velocity, UC=rho*e",
    }
    as_momentum = {
        "u": vub / np.maximum(vrho, 1e-12),
        "momentum": vub,
        "energy": vuc,  # UC already total energy density, UB=rho*u
        "label": "UB=rho*u, UC=rho*E",
    }
    as_momentum_internal = {
        "u": vub / np.maximum(vrho, 1e-12),
        "momentum": vub,
        "energy": vuc + 0.5 * vub ** 2 / np.maximum(vrho, 1e-12),
        "label": "UB=rho*u, UC=rho*e",
    }
    budget = expected(r_outer)
    readings = {}
    for name, reading in (
        ("ub_is_velocity", as_velocity),
        ("ub_is_momentum_uc_total", as_momentum),
        ("ub_is_momentum_uc_internal", as_momentum_internal),
    ):
        totals = conserved(vr, vrho, reading["momentum"], reading["energy"], r_outer)
        p = (GAMMA - 1.0) * (
            vuc if "internal" in name or name == "ub_is_velocity" else vuc - 0.5 * vub ** 2 / np.maximum(vrho, 1e-12)
        )
        # Rankine-Hugoniot particle speed from the shocked cell just inside ambient.
        p2 = float(p[iex])
        rho2 = float(vrho[iex])
        dup = max(1.0 / RHO_AMB - 1.0 / rho2, 0.0)
        u_rh = math.sqrt(max((p2 - P_ATM) * dup, 0.0))
        readings[name] = {
            "label": reading["label"],
            "totals": totals,
            "mass_error_rel": (totals["mass_kg"] - budget["mass_kg"]) / budget["mass_kg"],
            "energy_error_rel": (totals["energy_j"] - budget["energy_j"]) / budget["energy_j"],
            "shock_r_m": float(vr[iex]),
            "shock_u_m_s": float(reading["u"][iex]),
            "shock_u_rankine_m_s": u_rh,
            "shock_p_pa": p2,
        }
        print(
            name,
            f"mass={totals['mass_kg']:.4f}",
            f"E={totals['energy_j']:.4e}",
            f"u={reading['u'][iex]:.1f}",
            f"u_rh={u_rh:.1f}",
            flush=True,
        )

    case_dir = run_ggui_at(meta["t_s"])
    ggui = load_ggui(case_dir)
    g_tot = conserved(ggui["r"], ggui["rho"], ggui["rhoU"], ggui["rhoE"], r_outer)
    # Quiescent-cell check: rhoE should equal p/(gamma-1) where velocity is ~0.
    quiet = np.where(np.abs(ggui["u"]) < 1.0)[0]
    quiet_i = int(quiet[-1]) if quiet.size else int(np.argmax(ggui["r"]))
    ggui_identity = {
        "t_s": ggui["t_s"],
        "quiet_r_m": float(ggui["r"][quiet_i]),
        "quiet_p_pa": float(ggui["p"][quiet_i]),
        "quiet_rhoE": float(ggui["rhoE"][quiet_i]),
        "p_over_gamma_minus_1": float(ggui["p"][quiet_i] / (GAMMA - 1.0)),
        "quiet_rhoU": float(ggui["rhoU"][quiet_i]),
        "quiet_rho_times_u": float(ggui["rho"][quiet_i] * ggui["u"][quiet_i]),
    }
    print("ggui quiet", ggui_identity, flush=True)
    print(
        "ggui totals",
        f"mass={g_tot['mass_kg']:.4f}",
        f"mom={g_tot['radial_momentum_kg_m_s']:.4e}",
        f"E={g_tot['energy_j']:.4e}",
        flush=True,
    )

    common = vr[(vr >= ggui["r"][0]) & (vr <= min(vr[-1], ggui["r"][-1]))]
    g_u = interp(ggui["r"], ggui["u"], common)
    g_rho = interp(ggui["r"], ggui["rho"], common)
    g_p = interp(ggui["r"], ggui["p"], common)
    g_rhoU = interp(ggui["r"], ggui["rhoU"], common)
    v_u_vel = interp(vr, vub, common)
    v_u_mom = interp(vr, vub / np.maximum(vrho, 1e-12), common)
    v_rho = interp(vr, vrho, common)
    v_p = interp(vr, (GAMMA - 1.0) * (vuc - 0.5 * vub ** 2 / np.maximum(vrho, 1e-12)), common)
    v_p_internal = interp(vr, (GAMMA - 1.0) * vuc, common)

    def rel(a, b):
        return float(np.nanmax(np.abs(a - b)) / max(np.nanmax(np.abs(b)), 1e-9))

    profile = {
        "u_if_UB_is_velocity_max_rel": rel(g_u, v_u_vel),
        "u_if_UB_is_momentum_max_rel": rel(g_u, v_u_mom),
        "rhoU_vs_UB_max_rel": rel(g_rhoU, interp(vr, vub, common)),
        "rho_max_rel": rel(g_rho, v_rho),
        "p_if_UC_total_max_rel": rel(g_p, v_p),
        "p_if_UC_internal_max_rel": rel(g_p, v_p_internal),
    }
    print("profile", json.dumps(profile, indent=2), flush=True)

    fig, axes = plt.subplots(3, 1, figsize=(8.2, 8.2), sharex=True)
    axes[0].plot(vr, vrho, label="VIPER density", color="#1f4e79")
    axes[0].plot(ggui["r"], ggui["rho"], label="GGUI density", color="#c45911")
    axes[0].set_ylabel("density [kg/m3]")
    axes[1].plot(vr, v_p if False else (GAMMA - 1.0) * (vuc - 0.5 * vub ** 2 / np.maximum(vrho, 1e-12)) / 1e3, label="VIPER p from rho*E", color="#1f4e79")
    axes[1].plot(ggui["r"], ggui["p"] / 1e3, label="GGUI p", color="#c45911")
    axes[1].set_ylabel("pressure [kPa]")
    axes[2].plot(vr, vub / np.maximum(vrho, 1e-12), label="VIPER UB/rho", color="#1f4e79")
    axes[2].plot(ggui["r"], ggui["u"], label="GGUI radial velocity", color="#c45911")
    axes[2].set_ylabel("velocity [m/s]")
    axes[2].set_xlabel("radius [m]")
    for ax in axes:
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
        ax.set_xlim(0.0, r_outer)
    fig.suptitle(f"Remap state at t = {meta['t_s']*1e3:.3f} ms (GGUI {ggui['t_s']*1e3:.3f} ms)")
    fig.tight_layout()
    rc.PLOTS.mkdir(parents=True, exist_ok=True)
    fig.savefig(PLOT, dpi=120)
    plt.close(fig)

    payload = {
        "jwl_note": "Separate from this remap check. Both JWL cases used TNT constants; GGUI names the phase c4.",
        "viper_meta": meta,
        "budget_to_viper_radius": budget,
        "readings": readings,
        "ggui_identity": ggui_identity,
        "ggui_totals_to_viper_radius": g_tot,
        "ggui_mass_error_rel": (g_tot["mass_kg"] - budget["mass_kg"]) / budget["mass_kg"],
        "ggui_energy_error_rel": (g_tot["energy_j"] - budget["energy_j"]) / budget["energy_j"],
        "profile_at_same_time": profile,
        "ggui_case": case_dir,
        "plot": str(PLOT),
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print("WROTE", OUT, flush=True)


if __name__ == "__main__":
    main()
