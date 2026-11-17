"""Top-level size report for the GGUI workspace. Read only."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(r"C:\Users\migun\Desktop\GGUI")


def dir_size(path: Path) -> int:
    total = 0
    for base, dirs, files in os.walk(path, followlinks=False):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            try:
                total += os.path.getsize(os.path.join(base, name))
            except OSError:
                continue
    return total


def main() -> None:
    rows = []
    for child in sorted(ROOT.iterdir(), key=lambda p: p.name.lower()):
        if child.is_file():
            try:
                size = child.stat().st_size
            except OSError:
                size = 0
            rows.append((size, child.name + " [file]"))
            print(f"{size/1e9:8.3f} GB  {child.name}", flush=True)
            continue
        size = dir_size(child)
        rows.append((size, child.name))
        print(f"{size/1e9:8.3f} GB  {child.name}/", flush=True)
    rows.sort(reverse=True)
    total = sum(size for size, _ in rows)
    print(f"TOTAL {total/1e9:.3f} GB", flush=True)


if __name__ == "__main__":
    main()
