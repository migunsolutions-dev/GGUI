"""Remove leftover generated case directories, keeping reports and scripts."""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(r"C:\Users\migun\Desktop\GGUI")
PARENTS = [
    ROOT / "_val_ex2",
    ROOT / "_val_ex2_followup",
    ROOT / "_val_m1",
    ROOT / "_wsl_solver_val",
]
MANIFEST = ROOT / "validation" / "disk_audit" / "deleted_manifest.txt"


def main() -> None:
    lines = []
    for parent in PARENTS:
        if not parent.is_dir():
            continue
        for child in parent.iterdir():
            if not child.is_dir():
                continue
            if not ((child / "constant").is_dir() or (child / "system").is_dir()):
                continue
            shutil.rmtree(child)
            lines.append(child.relative_to(ROOT).as_posix())
            print("removed", lines[-1], flush=True)
    extra = MANIFEST.read_text(encoding="utf-8") if MANIFEST.is_file() else ""
    extra += "\n# leftover generated cases kept out of the size estimate\n"
    extra += "\n".join(lines) + "\n"
    MANIFEST.write_text(extra, encoding="utf-8")


if __name__ == "__main__":
    main()
