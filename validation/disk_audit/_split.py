"""Sizes one level under the two trees that need a keep/delete split."""
import os
from pathlib import Path

def kids(path: Path):
    rows = []
    for child in path.iterdir():
        total = 0
        if child.is_file():
            total = child.stat().st_size
        else:
            for base, dirs, files in os.walk(child):
                for name in files:
                    try:
                        total += os.path.getsize(os.path.join(base, name))
                    except OSError:
                        pass
        rows.append((total, child.name))
    for size, name in sorted(rows, reverse=True)[:15]:
        print(f"{size/1e9:8.3f} GB  {name}")

root = Path(r"C:\Users\migun\Desktop\GGUI")
print("phase_d")
kids(root / "_ig_plan_scratch" / "phase_d")
print("viper_1d")
kids(root / "validation" / "viper_1d")
