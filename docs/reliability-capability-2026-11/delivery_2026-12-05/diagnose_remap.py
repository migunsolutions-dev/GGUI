"""Distinguish the stored remap representation from the shell-sum difference."""
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from validation.remap import (  # noqa: E402
    conserved_on_common_volume,
    ideal_energy_density,
    load_physical_radial_profile,
    resolve_stored_field_name,
)
from validation.spatial import list_saved_times, read_cell_centres, read_vol_field  # noqa: E402

SRC = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_1D_valRemap_20261113_152937"
DST = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_valRemap_20261113_153140"
CENTRE = (0.0, 0.5, 0.0)


def nearest(case, target):
    times = list_saved_times(case)
    return min(times, key=lambda item: abs(item[0] - target))


def main() -> None:
    source_time, source_label = nearest(SRC, 0.000108896)
    dest_time, dest_label = nearest(DST, 0.0)
    report = {
        "source_time": source_time,
        "source_label": source_label,
        "destination_time": dest_time,
        "destination_label": dest_label,
        "source_rho_file": resolve_stored_field_name(SRC, source_label, "rho"),
        "destination_rho_file": resolve_stored_field_name(DST, dest_label, "rho"),
    }
    alpha = read_vol_field(DST, dest_label, "alpha.c4")
    report["destination_alpha_minmax"] = [float(np.min(alpha)), float(np.max(alpha))] if alpha is not None else None
    rho_s, rho_sv, _ = load_physical_radial_profile(SRC, source_label, "rho", dim="1d", charge_centre=CENTRE)
    rho_t, rho_tv, _ = load_physical_radial_profile(
        DST, dest_label, "rho", dim="2d", charge_centre=CENTRE, ray_half_width=0.02, direction="+X"
    )
    a_s, a_sv, _ = load_physical_radial_profile(SRC, source_label, "alpha.c4", dim="1d", charge_centre=CENTRE)
    a_t, a_tv, _ = load_physical_radial_profile(
        DST, dest_label, "alpha.c4", dim="2d", charge_centre=CENTRE, ray_half_width=0.02, direction="+X"
    )
    mass = conserved_on_common_volume("Total mass", rho_s, rho_sv, rho_t, rho_tv, geometry="shell")
    product_s = rho_sv * np.interp(rho_s, a_s, a_sv)
    product_t = rho_tv * np.interp(rho_t, a_t, a_tv)
    product = conserved_on_common_volume("Product mass", rho_s, product_s, rho_t, product_t, geometry="shell")
    p_s, p_sv, _ = load_physical_radial_profile(SRC, source_label, "p", dim="1d", charge_centre=CENTRE)
    p_t, p_tv, _ = load_physical_radial_profile(
        DST, dest_label, "p", dim="2d", charge_centre=CENTRE, ray_half_width=0.02, direction="+X"
    )
    energy = conserved_on_common_volume(
        "Total energy", p_s, ideal_energy_density(p_sv), p_t, ideal_energy_density(p_tv), geometry="shell"
    )
    report["shell"] = {
        name: {"source": row.source, "destination": row.destination, "relative": row.relative}
        for name, row in (("mass", mass), ("product", product), ("energy", energy))
    }
    centres = read_cell_centres(DST, dest_label)
    rho = read_vol_field(DST, dest_label, report["destination_rho_file"])
    if centres is not None and rho is not None:
        count = min(len(centres), len(rho))
        radius = np.linalg.norm(np.asarray(centres[:count], dtype=float) - np.asarray(CENTRE), axis=1)
        inside = radius <= 0.5
        cell = 0.015
        theta = 2.0 * np.deg2rad(5.0)
        volume = theta * np.maximum(np.asarray(centres[:count, 0], dtype=float), 0.0) * cell * cell
        wedge_mass = float(np.sum(rho[:count][inside] * volume[inside]))
        report["destination_cell_volume_mass_scaled_kg"] = wedge_mass * (4.0 * np.pi / theta)
        report["destination_cells_inside_0.5m"] = int(np.count_nonzero(inside))
    rho_file = read_vol_field(SRC, source_label, "rho")
    rho_air = read_vol_field(SRC, source_label, "rho.air")
    rho_c4 = read_vol_field(SRC, source_label, "rho.c4")
    alpha_s = read_vol_field(SRC, source_label, "alpha.c4")
    if all(item is not None for item in (rho_file, rho_air, rho_c4, alpha_s)):
        n = min(len(rho_file), len(rho_air), len(rho_c4), len(alpha_s))
        mixture = alpha_s[:n] * rho_c4[:n] + (1.0 - alpha_s[:n]) * rho_air[:n]
        report["source_rho_matches_mixture_max_abs"] = float(np.max(np.abs(rho_file[:n] - mixture)))
    if rho_t.size > 2 and rho_s.size > 2:
        sampled = np.interp(rho_t, rho_s, rho_sv)
        report["ray_versus_linear_sample_max_rel"] = float(
            np.max(np.abs(rho_tv - sampled)) / max(float(np.max(np.abs(sampled))), 1.0)
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
