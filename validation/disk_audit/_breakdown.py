"""One-level breakdown of the large untracked run trees."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(r"C:\Users\migun\Desktop\GGUI")
NAMES = (
    "_amr_tuning_run01",
    "_val_b4",
    "_ig_plan_scratch",
    "_val_band_seed",
    "_val_m2",
    "_val_b2",
    "_audit_building3d_ggui",
    "_val_release_spatial",
    "_val_ex1",
    "_val_b1",
    "validation",
    "_ref_src",
)


def size_of(path: Path, limit_depth: int = 0) -> int:
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    total = 0
    for base, dirs, files in os.walk(path, followlinks=False):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(base, name))
            except OSError:
                continue
    return total


def main() -> None:
    for name in NAMES:
        path = ROOT / name
        print(f"\n== {name}", flush=True)
        if not path.exists():
            print(" missing")
            continue
        children = list(path.iterdir())
        rows = []
        for child in children:
            rows.append((size_of(child), child.name, "dir" if child.is_dir() else "file"))
        rows.sort(reverse=True)
        for size, child, kind in rows[:12]:
            print(f"  {size/1e9:8.3f} GB  {child}{'/' if kind=='dir' else ''}", flush=True)
        print(f"  children={len(children)}", flush=True)


if __name__ == "__main__":
    main()
