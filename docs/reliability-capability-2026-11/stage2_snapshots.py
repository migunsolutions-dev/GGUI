"""Save meridional snapshots of saved meshes. Computational view only."""
from __future__ import annotations

import math
import os
import re

os.environ.setdefault("MPLBACKEND", "Agg")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
OUT = os.path.join(os.path.dirname(__file__), "stage2-meshes")
CHARGE_R = 0.06641271894185598
COLORS = {0: "#313695", 1: "#74add1", 2: "#fee090", 3: "#f46d43", 4: "#a50026"}


def _after(text: str) -> str:
    match = re.search(r"\n\d+\s*\n\(", text)
    return text[match.end():]


def _points(path: str):
    pts = []
    for line in _after(open(path, encoding="utf-8", errors="replace").read()).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped.startswith("("):
            x, y, z = (float(part) for part in stripped.strip("()").split())
            pts.append((x, y, z))
    return pts


def _faces(path: str):
    faces = []
    for line in _after(open(path, encoding="utf-8", errors="replace").read()).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if "(" in stripped:
            inside = stripped[stripped.index("(") + 1:stripped.rindex(")")]
            faces.append([int(part) for part in inside.split()])
    return faces


def _labels(path: str):
    values = []
    for line in _after(open(path, encoding="utf-8", errors="replace").read()).splitlines():
        stripped = line.strip()
        if stripped == ")":
            break
        if stripped and stripped != "(":
            values.append(int(stripped))
    return values


def centres(time_dir: str):
    points = _points(os.path.join(time_dir, "polyMesh", "points"))
    faces = _faces(os.path.join(time_dir, "polyMesh", "faces"))
    owner = _labels(os.path.join(time_dir, "polyMesh", "owner"))
    neighbour_path = os.path.join(time_dir, "polyMesh", "neighbour")
    neighbour = _labels(neighbour_path) if os.path.isfile(neighbour_path) else []
    n_cells = max(owner) + 1
    acc = [[0.0, 0.0, 0.0, 0] for _ in range(n_cells)]
    face_centres = []
    for face in faces:
        cx = cy = cz = 0.0
        for point in face:
            x, y, z = points[point]
            cx += x
            cy += y
            cz += z
        count = float(len(face))
        face_centres.append((cx / count, cy / count, cz / count))
    for centre, cell in zip(face_centres, owner):
        slot = acc[cell]
        slot[0] += centre[0]
        slot[1] += centre[1]
        slot[2] += centre[2]
        slot[3] += 1
    for centre, cell in zip(face_centres, neighbour):
        slot = acc[cell]
        slot[0] += centre[0]
        slot[1] += centre[1]
        slot[2] += centre[2]
        slot[3] += 1
    return [(slot[0] / slot[3], slot[1] / slot[3], slot[2] / slot[3]) for slot in acc]


def write_cell_level_field(case: str, time_name: str) -> None:
    time_dir = os.path.join(ROOT, case, time_name)
    levels = _labels(os.path.join(time_dir, "polyMesh", "cellLevel"))
    donor = open(os.path.join(time_dir, "p"), encoding="utf-8", errors="replace").read()
    boundary = donor.split("boundaryField", 1)[1]
    body = "\n".join(str(level) for level in levels)
    text = f"""FoamFile
{{
    format      ascii;
    class       volScalarField;
    location    "{time_name}";
    object      cellLevel;
}}
dimensions      [0 0 0 0 0 0 0];
internalField   nonuniform List<scalar>
{len(levels)}
(
{body}
)
;
boundaryField{boundary}"""
    with open(os.path.join(time_dir, "cellLevel"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def save_one(case: str, time_name: str, note: str) -> str:
    time_dir = os.path.join(ROOT, case, time_name)
    level = _labels(os.path.join(time_dir, "polyMesh", "cellLevel"))
    xyz = centres(time_dir)
    radius = [math.hypot(x, z) for x, _y, z in xyz]
    height = [y for _x, y, _z in xyz]
    fig, ax = plt.subplots(figsize=(7.2, 6.4))
    for value in range(0, 5):
        xs = [r for r, lv in zip(radius, level) if lv == value]
        ys = [h for h, lv in zip(height, level) if lv == value]
        if xs:
            ax.scatter(xs, ys, s=4, c=COLORS[value], linewidths=0, label=str(value))
    arc_r = [CHARGE_R * math.cos(math.pi * i / 80.0) for i in range(41)]
    arc_z = [CHARGE_R * math.sin(math.pi * i / 80.0) for i in range(41)]
    ax.plot(arc_r, arc_z, color="#c0392b", linewidth=1.4)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(0, max(radius) * 1.02)
    ax.set_ylim(0, max(height) * 1.02)
    ax.set_xlabel("radius (m)")
    ax.set_ylabel("height (m)")
    ax.set_title(f"{case}  t={time_name} s  {len(level)} cells\n{note}")
    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=COLORS[value], markersize=6, label=str(value))
        for value in range(0, 5)
    ]
    ax.legend(handles=handles, title="level", loc="upper right", frameon=True)
    fig.tight_layout()
    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, f"{case}_{time_name.replace('.', '_')}.png")
    fig.savefig(dest, dpi=140)
    plt.close(fig)
    return dest


def main() -> None:
    jobs = (
        ("hemi_ref_L4", "1e-05", "baseline, early unrefine already happened"),
        ("hemi_keep_seed", "1e-05", "charge still entirely level 4"),
        ("hemi_ref_L4", "4e-05", "baseline at 40 µs, front near the boundary"),
        ("hemi_keep_seed", "4e-05", "same settings plus beginUnrefine 10 µs"),
        ("hemi_interval_12_long", "4e-05", "adaptation every 12 steps"),
        ("hemi_domain_4d_long", "4e-05", "domain side 4D, coarse far field remains"),
    )
    for case, time_name, note in jobs:
        write_cell_level_field(case, time_name)
        print(save_one(case, time_name, note))


if __name__ == "__main__":
    main()
