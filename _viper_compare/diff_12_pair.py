"""Dump HDF5 + JSON + artifact evidence for the 12.zip pair."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from viper_compare.vip_diff import diff_vips, read_remap_identity

LEFT = r"C:\VIPER_COMPARE\templates\12_pair\1\No_Remap.vip"
RIGHT = r"C:\VIPER_COMPARE\templates\12_pair\2\Remap.vip"
OUT = r"C:\VIPER_COMPARE\templates\12_pair\hdf5_diff.json"


def main() -> int:
    d = diff_vips(LEFT, RIGHT)
    d["identity_no_remap"] = read_remap_identity(LEFT)
    d["identity_remap"] = read_remap_identity(RIGHT)
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(d, handle, indent=2, default=str)
    print("n", d["n_left"], d["n_right"])
    print("only_left", d["only_left"])
    print("only_right", d["only_right"])
    print("CHANGED", len(d["changed"]))
    for rec in d["changed"]:
        print(
            f"  {rec['class']:22s} {rec['name']:30s} "
            f"L={rec['left']!r} R={rec['right']!r}"
        )
    print("REMAP_ENABLING", json.dumps(d["remap_enabling"], indent=2))
    print("IDENT L", d["identity_no_remap"])
    print("IDENT R", d["identity_remap"])
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
