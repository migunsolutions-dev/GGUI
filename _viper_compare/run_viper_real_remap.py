"""Build identity-preserving VIPs and run VIPER 1d / 2d / 1d 2d."""
from __future__ import annotations

import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from viper_compare.harness import (
    NO_REMAP_JSON,
    NO_REMAP_VIP,
    REMAP_JSON,
    REMAP_VIP,
    _write_json,
    _write_vip_json,
)
from viper_compare.physics import default_test
from viper_compare.remap_proof import remap_propagation_report, require_remap_propagation
from viper_compare.vip_diff import assert_remap_identity
from viper_compare.vip_gauges import build_model
from viper_compare.viper_run import require_nonempty_th, run_viper

OUT = r"C:\VIPER_COMPARE\20260905_real_remap"


def main() -> int:
    spec = default_test()
    os.makedirs(os.path.join(OUT, "config"), exist_ok=True)
    gauges_1d_full = spec.gauges_1d()
    gauges_1d_remap = [(r, lab) for r, lab in gauges_1d_full if r < spec.r_remap_m - 1e-12]
    gauges_2d = spec.gauges_2d()
    vip_full = os.path.join(OUT, "config", "compare_full.vip")
    vip_remap = os.path.join(OUT, "config", "compare_remap.vip")
    build_model(NO_REMAP_VIP, vip_full, gauges_1d=gauges_1d_full, gauges_2d=gauges_2d)
    build_model(REMAP_VIP, vip_remap, gauges_1d=gauges_1d_remap, gauges_2d=gauges_2d)
    ident_d = assert_remap_identity(vip_full, remapflag=0, shape=1)
    ident_r = assert_remap_identity(vip_remap, remapflag=1, shape=0)
    print("DIRECT", ident_d)
    print("REMAP", ident_r)
    json_1d = _write_vip_json(
        spec, os.path.join(OUT, "config", "mods_1d.json"), spec.domain_1d_m, NO_REMAP_JSON
    )
    json_2d = _write_vip_json(
        spec, os.path.join(OUT, "config", "mods_2d.json"), spec.domain_1d_m, NO_REMAP_JSON
    )
    json_remap = _write_vip_json(
        spec, os.path.join(OUT, "config", "mods_1d_to_2d.json"), spec.r_remap_m, REMAP_JSON
    )

    results = {}
    for name, dest, vip, mods, stages, need_1d, need_2d in (
        ("1d", os.path.join(OUT, "viper", "1d"), vip_full, json_1d, ["1d"], True, False),
        ("2d_direct", os.path.join(OUT, "viper", "2d_direct"), vip_full, json_2d, ["2d"], False, True),
        ("1d_to_2d", os.path.join(OUT, "viper", "1d_to_2d"), vip_remap, json_remap, ["1d", "2d"], True, True),
    ):
        os.makedirs(dest, exist_ok=True)
        shutil.copy2(vip, os.path.join(dest, "model.vip"))
        shutil.copy2(mods, os.path.join(dest, "mods.json"))
        print(f"RUN {name} {stages} ...", flush=True)
        run = run_viper(
            case_dir=dest,
            vip_path=os.path.join(dest, "model.vip"),
            json_path=os.path.join(dest, "mods.json"),
            stages=stages,
        )
        print(f"  rc={run['returncode']} wall={run['wall_s']:.1f}s", flush=True)
        require_nonempty_th(run, need_1d=need_1d, need_2d=need_2d)
        if name == "1d_to_2d":
            prop = require_remap_propagation(dest)
            run["propagation"] = prop
            print("  PROPAGATION", prop, flush=True)
        else:
            run["propagation"] = remap_propagation_report(dest)
        results[name] = {k: run[k] for k in run if k != "argv"}
        results[name]["argv"] = run["argv"]

    payload = {
        "ident_direct": ident_d,
        "ident_remap": ident_r,
        "provided_remap_ref": remap_propagation_report(
            r"C:\VIPER_COMPARE\templates\12_pair\2"
        ),
        "results": results,
    }
    _write_json(os.path.join(OUT, "viper_real_remap.json"), payload)
    print(json.dumps({k: payload[k] for k in payload if k != "results"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
