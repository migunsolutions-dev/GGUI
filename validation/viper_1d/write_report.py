"""Rebuild the report from completed runs. Does not launch VIPER or blastFoam."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_compare as rc
from finish_compare import GGUI_DONE, VIPER_WALL, jwl_spec

WORK = Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work")


def main():
    specs = [s for s in rc._case_specs() if s["fair"]]
    specs.append(jwl_spec())
    ggui_extra = {
        "jwl_tnt_r1": (WORK / "ViperCmp_jwl_tnt_r1_20261003_133636", 31.5),
    }
    viper_extra = {"jwl_tnt_r1": 3.81}
    compared = []
    viper_runs = []
    ggui_runs = []
    for spec in specs:
        case_dir = rc.CASES / spec["id"] / "viper"
        summary = (case_dir / "viper_RunSummary.txt").read_text(encoding="utf-8", errors="replace")
        wall = VIPER_WALL.get(spec["id"], viper_extra.get(spec["id"]))
        vres = {
            "ok": True,
            "wall_s": wall,
            "th_1d_p": str(case_dir / "viper1d_th_overpressure.txt"),
            "summary": summary,
            "returncode": 0,
        }
        if spec["id"] in GGUI_DONE:
            ggui_dir, ggui_wall = GGUI_DONE[spec["id"]]
        else:
            ggui_dir, ggui_wall = ggui_extra[spec["id"]]
        gres = {"ok": True, "case_dir": str(ggui_dir), "wall_s": ggui_wall, "returncode": 0}
        one = rc._compare_case(spec, vres, gres)
        rc._plot_case(spec, one)
        one.pop("curves")
        compared.append(one)
        viper_runs.append(vres)
        ggui_runs.append(gres)
        for row in one["rows"]:
            print(
                spec["id"],
                row["radius_m"],
                "ta%",
                row["pct_arrival"],
                "P%",
                row["pct_peak"],
                "I%",
                row["pct_impulse"],
                row["viper"]["duration_note"],
                row["ggui"]["duration_note"],
                flush=True,
            )

    remap = rc._remap_compare(
        rc.CASES / "ig_1kg_remap" / "viper",
        str(WORK / "ViperCmp_ig_1kg_r1_remap_20261003_133710"),
    )
    print("shock", remap["viper_shock_m"], remap["ggui_shock_m"], flush=True)
    print("fields", json.dumps(remap["fields"], indent=2), flush=True)
    payload = {
        "exe": rc.VIPER_EXE,
        "base_vip": str(rc.BASE_VIP),
        "specs": specs,
        "viper": viper_runs,
        "ggui": ggui_runs,
        "compared": compared,
        "remap": remap,
    }
    rc.RESULTS.mkdir(parents=True, exist_ok=True)
    (rc.RESULTS / "comparison.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    rc._write_report(payload)
    print("WROTE", rc.RESULTS / "REPORT.md", flush=True)


if __name__ == "__main__":
    main()
