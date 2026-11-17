"""Finish the comparison from completed IG runs, plus one working TNT JWL pair and the remap pair."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_compare as rc
from viper_compare.vip_gauges import build_model
from viper_compare.viper_run import VIPER_EXE, run_viper

WORK = Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work")
GGUI_DONE = {
    "ig_1kg_r1": (WORK / "ViperCmp_ig_1kg_r1_20261003_132248", 19.4),
    "ig_8kg_r1": (WORK / "ViperCmp_ig_8kg_r1_20261003_132312", 8.4),
    "ig_comp1_r2": (WORK / "ViperCmp_ig_comp1_r2_20261003_132326", 177.0),
}
VIPER_WALL = {"ig_1kg_r1": 1.7, "ig_8kg_r1": 1.5, "ig_comp1_r2": 5.7}
KINGERY = Path(
    r"C:\Program Files\viperblast_1.31\examples\Example07_Kingery_comparisons_JWLAB\Kingery_comparisons_JWLr01dr01.vip"
)


def jwl_spec():
    # Working method-2 TNT from the installed example. 3.json is not used:
    # applying it made VIPER write t = 1e9 s and vacuum gauges.
    params = {
        "atmosp_od": 101325.0,
        "atmost_od": 288.0,
        "cellsize_od": 0.001,
        "cfl_od": 0.5,
        "charge_density_od": 1630.0,
        "charge_energy_od": 4294480.0,
        "charge_mass_od": 1.0,
        "composition_od": 10,
        "domain_radius_od": 1.0,
        "jwl_od_a1": 371200000000.0,
        "jwl_od_a2": 3231000064.0,
        "jwl_od_r1": 4.15,
        "jwl_od_r2": 0.95,
        "jwl_od_omega": 0.30,
        "jwl_od_e0": 4294480.0,
        "jwl_od_rho": 1630.0,
        "jwl_od_dcj": 6930.0,
        "jwl_od_pcj": 2.1e10,
        "jwl_od_abefact": 1.0,
        "jwl_od_abetime": 1.0,
        "method_od": 2,
        "jwlflag_od": 0,
    }
    return {
        "id": "jwl_tnt_r1",
        "fair": False,
        "source": "Example07 Kingery JWLr01dr01.vip, mass set to 1 kg, domain 1 m, dx 1 mm",
        "title": "TNT JWL, 1 kg, domain 1 m (initiation models differ)",
        "note": (
            "VIPER method 2 from the installed LLNL TNT example (composition 10, "
            "rho 1630 kg/m3, e0 4.29448e6 J/kg, A/B/R/omega matching the GGUI TNT table). "
            "Not a fair scored error: VIPER detonation velocity is 6930 m/s with afterburn "
            "factor 1 and afterburn time 1 s; GGUI initiation velocity is the generator's "
            "fixed 7850 m/s with a pressure-based reaction rate. "
            "Desktop 3.json (composition 0, rho 1540, e0 5.4e6, method 2) did not produce "
            "a physical history: the time column stayed at 1e9 s and the gauges read vacuum."
        ),
        "params": params,
        "gauges": (0.25, 0.50, 0.75),
        "ggui_source": rc.SOURCE_MODEL_JWL,
        "remap": False,
    }


def existing_viper(spec):
    case_dir = rc.CASES / spec["id"] / "viper"
    summary = (case_dir / "viper_RunSummary.txt").read_text(encoding="utf-8", errors="replace")
    return {
        "ok": True,
        "wall_s": VIPER_WALL[spec["id"]],
        "th_1d_p": str(case_dir / "viper1d_th_overpressure.txt"),
        "summary": summary,
        "returncode": 0,
    }


def main():
    rc.PLOTS.mkdir(parents=True, exist_ok=True)
    specs = [s for s in rc._case_specs() if s["fair"]]
    compared = []
    viper_runs = []
    ggui_runs = []
    for spec in specs:
        vres = existing_viper(spec)
        ggui_dir, ggui_wall = GGUI_DONE[spec["id"]]
        gres = {"ok": True, "case_dir": str(ggui_dir), "wall_s": ggui_wall, "returncode": 0}
        one = rc._compare_case(spec, vres, gres)
        rc._plot_case(spec, one)
        one.pop("curves")
        compared.append(one)
        viper_runs.append(vres)
        ggui_runs.append(gres)
        print(spec["id"], "gauges", len(one["rows"]), flush=True)

    spec = jwl_spec()
    case_dir = rc.CASES / spec["id"] / "viper"
    if case_dir.exists():
        import shutil
        shutil.rmtree(case_dir)
    case_dir.mkdir(parents=True)
    gauges = tuple((float(r), f"G{r:.2f}") for r in spec["gauges"])
    vip = build_model(
        str(KINGERY),
        str(case_dir / "model.vip"),
        gauges_1d=gauges,
        gauges_2d=((0.2, 0.5, "unused2d"),),
        reset_clocks=True,
    )
    rc._reset_clocks(Path(vip))
    # Keep the example composition and JWL; override only the case size.
    rc._write_modifier(
        {
            "charge_mass_od": 1.0,
            "domain_radius_od": 1.0,
            "cellsize_od": 0.001,
        },
        case_dir / "mods.json",
    )
    print("VIPER jwl_tnt_r1", flush=True)
    vres = run_viper(
        case_dir=str(case_dir),
        vip_path=vip,
        json_path=str(case_dir / "mods.json"),
        stages=("1d",),
        exe=VIPER_EXE,
        timeout_s=180,
    )
    summary = (case_dir / "viper_RunSummary.txt").read_text(encoding="utf-8", errors="replace")
    vres["ok"] = vres["returncode"] == 0 and not vres["th_1d_p_empty"] and "Method 2" in summary
    vres["summary"] = summary
    print("  viper", vres["ok"], vres["wall_s"], flush=True)
    gres = rc._run_ggui(spec)
    if vres["ok"] and gres["ok"]:
        one = rc._compare_case(spec, vres, gres)
        rc._plot_case(spec, one)
        one.pop("curves")
        specs.append(spec)
        compared.append(one)
        viper_runs.append(vres)
        ggui_runs.append(gres)

    handoff = rc.handoff_radius_m(1.0, 0.001)
    remap_spec = dict(specs[0])
    remap_spec["id"] = "ig_1kg_remap"
    params = dict(specs[0]["params"])
    params["domain_radius_od"] = handoff
    print(f"REMAP {handoff}", flush=True)
    vmap = rc._run_viper(remap_spec, params)
    gmap = rc._run_ggui(specs[0], remap_for_2d=True, radius=1.0)
    remap = None
    if vmap.get("ok") and gmap.get("ok"):
        remap = rc._remap_compare(rc.CASES / "ig_1kg_remap" / "viper", gmap["case_dir"])
        print("shock", remap["viper_shock_m"], remap["ggui_shock_m"], flush=True)
    else:
        remap = {"error": "remap pair failed", "viper_ok": vmap.get("ok"), "ggui_ok": gmap.get("ok")}

    payload = {
        "exe": VIPER_EXE,
        "base_vip": str(rc.BASE_VIP),
        "specs": specs[: len(compared)],
        "viper": viper_runs[: len(compared)],
        "ggui": ggui_runs[: len(compared)],
        "compared": compared,
        "remap": remap,
    }
    rc.RESULTS.mkdir(parents=True, exist_ok=True)
    (rc.RESULTS / "comparison.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    rc._write_report(payload)
    print("WROTE", rc.RESULTS / "REPORT.md", flush=True)


if __name__ == "__main__":
    main()
