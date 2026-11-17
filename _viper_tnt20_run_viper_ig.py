"""VIPER 1D nogui matching the visible window: 20 kg, 1600 kg/m3, 4.52e6, dx=0.005, R=20."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from viper_compare.viper_run import run_viper

OUT = Path(r"C:\VIPER_COMPARE\20261117_tnt20_20m\viper")


def main() -> int:
    result = run_viper(
        case_dir=str(OUT / "nogui_ig"),
        vip_path=str(OUT / "tnt20_20m.vip"),
        json_path=str(OUT / "tnt20_20m_ig_window.json"),
        stages=("1d",),
        timeout_s=1800,
    )
    print(json.dumps({k: v for k, v in result.items() if k != "files"}, indent=2), flush=True)
    print("files", result.get("files"), flush=True)
    return 0 if result.get("returncode") == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
