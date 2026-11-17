"""Run the multiphase names AUSM+ and AUSM+up. The C++ type names are not AUSMPlus."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "validation" / "jwl_flux"))

from viper_compare.ggui_run import run_allrun_with_optional_watchdog
import run_flux as rf

PAIRS = (("AUSM+", "AUSMp"), ("AUSM+up", "AUSMpup"))


def main() -> int:
    for scheme, folder in PAIRS:
        dest = rf.BASE.parent / f"JwlFlux_{folder}"
        print("running", scheme, "->", dest.name, flush=True)
        rf._prepare(dest, scheme)
        text = (dest / "system" / "fvSchemes").read_text(encoding="utf-8")
        if f"fluxScheme      {scheme};" not in text:
            print("PATCH FAILED", scheme, flush=True)
            return 1
        ran = run_allrun_with_optional_watchdog(
            case_dir=str(dest),
            log_dir=str(rf.OUT),
            prefix=folder,
            watchdog=True,
        )
        tail = rf._fatal_tail(dest)
        print(scheme, "wall", round(ran["wall_s"], 2), "rc", ran["returncode"], flush=True)
        if tail:
            print(tail[:400], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
