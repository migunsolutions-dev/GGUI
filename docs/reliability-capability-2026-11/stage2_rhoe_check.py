import os
import re

root = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2\hemi_domain_4d"


def values(time_name: str):
    text = open(os.path.join(root, time_name, "rhoE"), encoding="utf-8", errors="replace").read()
    match = re.search(r"internalField\s+nonuniform\s+List<scalar>\s+(\d+)", text)
    rows = []
    for line in text[match.end():].splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            rows.append(float(stripped))
    rows.sort()
    print(time_name, "n", len(rows), "min", rows[0], "p50", rows[len(rows)//2], "max", rows[-1])


for name in ("5e-06", "1e-05", "2e-05"):
    values(name)
