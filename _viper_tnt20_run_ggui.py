"""Run the prepared 20 kg TNT 1D GGUI/blastFoam case."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from viper_compare.ggui_run import run_allrun_with_optional_watchdog

CASE = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\TNT20_1D_20261117_131032"
LOG = r"C:\VIPER_COMPARE\20261117_tnt20_20m\ggui"


def main() -> int:
    result = run_allrun_with_optional_watchdog(
        case_dir=CASE,
        log_dir=LOG,
        prefix="tnt20_1d",
        watchdog=True,
    )
    Path(LOG, "run_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)
    return 0 if result.get("returncode") == 0 and not result.get("crashed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
