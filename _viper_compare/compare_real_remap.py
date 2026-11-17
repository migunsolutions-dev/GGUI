"""A/B/C comparison: new real VIPER remap vs existing valid GGUI cases."""
from __future__ import annotations

import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from viper_compare.analyze import pair_error, remap_eligible_rows
from viper_compare.extract import load_ggui_probe, parse_viper_th
from viper_compare.harness import _histories_to_rows, _write_json
from viper_compare.physics import default_test
from viper_compare.plots import plot_error_vs_r, plot_impulse_vs_r, plot_peak_vs_r, plot_pt_overlays
from validation.kb_propagation import copied_1d2d_radius_m

VIPER = r"C:\VIPER_COMPARE\20260905_real_remap\viper"
GGUI_1D = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_1D_viperCmp_20260904_222630"
GGUI_2D = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_viperDirect_20260905_012343"
GGUI_1D_SRC = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_1D_viperHandoff_20260905_011739"
GGUI_2D_R = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_2D_viperHandoff_20260905_011801"
OUT = r"C:\VIPER_COMPARE\20260905_real_remap"


def add_viper(rows, spec, case_dir, configuration, remapped, radii, labels, need_1d, receive):
    p_name = "viper1d_th_overpressure.txt" if need_1d else "viper2d_th_overpressure.txt"
    i_name = "viper1d_th_impulse.txt" if need_1d else "viper2d_th_impulse.txt"
    _, t, p = parse_viper_th(os.path.join(case_dir, p_name))
    _, _, i = parse_viper_th(os.path.join(case_dir, i_name))
    rows.extend(
        _histories_to_rows(
            solver="VIPER",
            configuration=configuration,
            dimension="1d" if need_1d else "2d",
            remapped=remapped,
            radii=list(radii),
            labels=list(labels),
            times=t,
            pressure=p,
            impulse=i,
            spec=spec,
            receive_r_max=receive,
            source_case=case_dir,
            source_file=os.path.join(case_dir, p_name),
        )
    )
    return t, p


def add_ggui(rows, spec, case, dim, configuration, remapped, radii, labels, receive):
    locs, t, p = load_ggui_probe(case, dim, "p")
    _, _, imp = load_ggui_probe(case, dim, "impulse")
    rows.extend(
        _histories_to_rows(
            solver="GGUI_BF",
            configuration=configuration,
            dimension=dim,
            remapped=remapped,
            radii=list(radii),
            labels=list(labels),
            times=t,
            pressure=p,
            impulse=None if imp.size == 0 else imp,
            spec=spec,
            receive_r_max=receive,
            source_case=case,
            source_file=case,
        )
    )
    return t, p


def errors(a, b, pair):
    by_r = {round(r["R_m"], 6): r for r in b}
    out = []
    for ra in a:
        rb = by_r.get(round(ra["R_m"], 6))
        if rb is None:
            continue
        if ra.get("remapped") and ra.get("dimension") == "2d":
            if not ra.get("independent_2d") or not rb.get("independent_2d"):
                continue
        item = pair_error(ra, rb)
        item["pair"] = pair
        out.append(item)
    return out


def main() -> int:
    spec = default_test()
    receive = copied_1d2d_radius_m(
        target_2d_case=GGUI_2D_R,
        source_1d_case=GGUI_1D_SRC,
        widget_mapped_radius=spec.r_remap_m,
    )
    rows = []
    add_viper(rows, spec, os.path.join(VIPER, "1d"), "1d", False, spec.r_gauges_1d, [g[1] for g in spec.gauges_1d()], True, None)
    add_viper(rows, spec, os.path.join(VIPER, "2d_direct"), "2d_direct", False, spec.r_gauges_2d, [g[2] for g in spec.gauges_2d()], False, None)
    add_viper(rows, spec, os.path.join(VIPER, "1d_to_2d"), "2d_remap", True, spec.r_gauges_2d, [g[2] for g in spec.gauges_2d()], False, spec.r_remap_m)
    add_ggui(rows, spec, GGUI_1D, "1d", "1d", False, spec.r_gauges_1d, [g[1] for g in spec.gauges_1d()], None)
    add_ggui(rows, spec, GGUI_2D, "2d", "2d_direct", False, spec.r_gauges_2d, [g[2] for g in spec.gauges_2d()], None)
    add_ggui(rows, spec, GGUI_2D_R, "2d", "2d_remap", True, spec.r_gauges_2d, [g[2] for g in spec.gauges_2d()], receive)

    def pick(solver, configuration):
        return [r for r in rows if r["solver"] == solver and r["configuration"] == configuration]

    err = (
        errors(pick("GGUI_BF", "1d"), pick("VIPER", "1d"), "1D GGUI vs VIPER")
        + errors(pick("GGUI_BF", "2d_direct"), pick("VIPER", "2d_direct"), "2D direct GGUI vs VIPER")
        + errors(pick("GGUI_BF", "2d_remap"), pick("VIPER", "2d_remap"), "2D remap GGUI vs VIPER")
    )
    os.makedirs(os.path.join(OUT, "extracted"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "plots"), exist_ok=True)
    _write_json(os.path.join(OUT, "extracted", "comparison_table.json"), rows)
    _write_json(os.path.join(OUT, "extracted", "errors.json"), err)
    fields = [
        "solver", "configuration", "dimension", "remapped", "gauge_label", "R_m",
        "independent_2d", "inside_remap", "peak_pressure_pa", "derived_impulse_pa_s",
        "peak_time_s",
    ]
    with open(os.path.join(OUT, "extracted", "comparison_table.csv"), "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    vis = [r for r in rows if not (r["dimension"] == "2d" and r["remapped"] and not r.get("independent_2d"))]
    plot_peak_vs_r(vis, os.path.join(OUT, "plots", "peak_vs_R.png"), x_key="R_m", xlabel="R [m] (actual physical location)")
    plot_impulse_vs_r(vis, os.path.join(OUT, "plots", "impulse_vs_R.png"))
    plot_error_vs_r(err, os.path.join(OUT, "plots", "error_vs_R.png"))

    summary = {
        "receive_ggui": receive,
        "independent_remap_rows": remap_eligible_rows(
            [r for r in rows if r["configuration"] == "2d_remap"]
        ),
        "errors": err,
        "ggui_cases": {"1d": GGUI_1D, "2d_direct": GGUI_2D, "2d_remap": GGUI_2D_R},
        "viper_dir": VIPER,
    }
    _write_json(os.path.join(OUT, "report", "compare_summary.json"), summary)
    print(json.dumps({"receive_ggui": receive, "errors": err}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
