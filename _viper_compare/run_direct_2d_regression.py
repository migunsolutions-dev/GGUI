"""Regenerate and rerun the successful direct 2D control case."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from viper_compare.ggui_run import generate_and_run, inputs_2d
from viper_compare.physics import default_test

RUN = r"C:\VIPER_COMPARE\20260904_222616"


def main() -> int:
    spec = default_test()
    log_dir = os.path.join(RUN, "ggui", "2d_direct_regression")
    print("Regenerating and running direct 2D control ...", flush=True)
    result = generate_and_run(
        prefix="Case_2D_viperDirect",
        inputs=inputs_2d(spec, remapped=False, cores=4),
        log_dir=log_dir,
        watchdog=False,
    )
    print(json.dumps({k: result[k] for k in result if k != "safe"}, indent=2), flush=True)
    with open(os.path.join(log_dir, "regression_result.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    return 0 if result["returncode"] == 0 and not result.get("crashed") else 2


if __name__ == "__main__":
    raise SystemExit(main())
