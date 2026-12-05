"""Surface pressure to a resultant force and a one-way LS-DYNA loads.k file.

Pressure is gauge pressure in pascals, positive when it compresses the face.
The face normal points from the fluid into the structure. At each common time
the resultant is the sum of pressure × area × normal over every face. A face
peak is not used, because faces need not peak together.

``*LOAD_SEGMENT`` applies positive pressure along the segment normal given by
the right-hand rule. Node order is written so that normal matches the face
normal above. Reconstruction reads the keyword file back; it does not run
LS-DYNA.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np


@dataclass(frozen=True)
class SurfaceFace:
    name: str
    node_ids: Tuple[int, int, int, int]
    corners: Tuple[Tuple[float, float, float], ...]
    times: Tuple[float, ...]
    pressure_pa: Tuple[float, ...]


@dataclass(frozen=True)
class Resultant:
    times: Tuple[float, ...]
    force_n: Tuple[Tuple[float, float, float], ...]
    incomplete: Tuple[str, ...]
    pressure_reference: str
    units: str


def _corners(face: SurfaceFace) -> np.ndarray:
    pts = np.asarray(face.corners, dtype=float)
    if pts.shape != (4, 3) or not np.all(np.isfinite(pts)):
        raise ValueError(f"{face.name} needs four finite corners")
    return pts


def face_area_normal(face: SurfaceFace) -> Tuple[float, np.ndarray]:
    pts = _corners(face)
    tri_a = np.cross(pts[1] - pts[0], pts[2] - pts[0])
    tri_b = np.cross(pts[2] - pts[0], pts[3] - pts[0])
    vector = 0.5 * (tri_a + tri_b)
    area = float(np.linalg.norm(vector))
    if area <= 0.0 or not math.isfinite(area):
        raise ValueError(f"{face.name} has no area")
    return area, vector / area


def _pressure_at(face: SurfaceFace, time: float) -> Optional[float]:
    times = np.asarray(face.times, dtype=float)
    pressure = np.asarray(face.pressure_pa, dtype=float)
    if times.size != pressure.size or times.size == 0 or not np.all(np.isfinite(times)):
        return None
    if not np.all(np.isfinite(pressure)):
        return None
    if time < float(np.min(times)) - 1e-15 or time > float(np.max(times)) + 1e-15:
        return None
    order = np.argsort(times)
    return float(np.interp(time, times[order], pressure[order]))


def resultant_force(
    faces: Sequence[SurfaceFace],
    times: Sequence[float],
    *,
    pressure_reference: str = "gauge pressure, 0 at the ambient pressure used by the source case",
) -> Resultant:
    grid = tuple(float(t) for t in times)
    incomplete: List[str] = []
    forces: List[Tuple[float, float, float]] = []
    geometry = []
    for face in faces:
        try:
            geometry.append((face, *face_area_normal(face)))
        except ValueError as exc:
            incomplete.append(str(exc))
    for time in grid:
        total = np.zeros(3, dtype=float)
        for face, area, normal in geometry:
            pressure = _pressure_at(face, time)
            if pressure is None:
                incomplete.append(f"{face.name} has no pressure at t={time:.6g} s")
                continue
            total += pressure * area * normal
        forces.append((float(total[0]), float(total[1]), float(total[2])))
    return Resultant(
        grid,
        tuple(forces),
        tuple(dict.fromkeys(incomplete)),
        pressure_reference,
        "time s, pressure Pa, length m, force N",
    )


def _node_order(face: SurfaceFace) -> Tuple[int, int, int, int]:
    area, normal = face_area_normal(face)
    del area
    pts = _corners(face)
    trial = np.cross(pts[1] - pts[0], pts[2] - pts[0])
    ids = face.node_ids
    if float(np.dot(trial, normal)) < 0.0:
        ids = (ids[0], ids[3], ids[2], ids[1])
    return ids


def write_loads_k(path: str, faces: Sequence[SurfaceFace]) -> None:
    lines = [
        "*KEYWORD",
        "$ GGUI one-way export. Pressure is gauge Pa. Positive pressure acts along the",
        "$ segment normal, and the node order follows the fluid-to-structure normal.",
        "$ Units: time s, pressure Pa, length m. This file was not executed in LS-DYNA.",
    ]
    for index, face in enumerate(faces, start=1):
        lines.append("*DEFINE_CURVE")
        lines.append("$#    lcid      sidr       sfa       sfo      offa      offo    dattyp     lcint")
        lines.append(f"{index:10d}{0:10d}{1.0:10.4g}{1.0:10.4g}{0.0:10.4g}{0.0:10.4g}{0:10d}{0:10d}")
        lines.append("$#                a1                  o1")
        for time, pressure in zip(face.times, face.pressure_pa):
            lines.append(f"{float(time):20.8g}{float(pressure):20.8g}")
        n1, n2, n3, n4 = _node_order(face)
        lines.append("*LOAD_SEGMENT")
        lines.append("$#    lcid        sf        at        n1        n2        n3        n4")
        lines.append(
            f"{index:10d}{1.0:10.4g}{0.0:10.4g}{n1:10d}{n2:10d}{n3:10d}{n4:10d}"
        )
        lines.append(f"$ face {face.name}")
    lines.append("*END")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")


def _floats(line: str) -> List[float]:
    return [float(part) for part in line.split()]


def reconstruct_loads_k(path: str) -> List[Tuple[int, Tuple[int, int, int, int], List[Tuple[float, float]]]]:
    """Return (curve id, node ids, [(time, pressure), ...]) for each segment."""
    with open(path, encoding="utf-8") as handle:
        rows = [line.strip() for line in handle if line.strip() and not line.startswith("$")]
    curves = {}
    segments = []
    index = 0
    while index < len(rows):
        row = rows[index]
        if row.startswith("*DEFINE_CURVE"):
            header = _floats(rows[index + 1])
            curve_id = int(header[0])
            index += 2
            samples = []
            while index < len(rows) and not rows[index].startswith("*"):
                time, pressure = _floats(rows[index])
                samples.append((time, pressure))
                index += 1
            curves[curve_id] = samples
            continue
        if row.startswith("*LOAD_SEGMENT"):
            header = _floats(rows[index + 1])
            segments.append(
                (int(header[0]), tuple(int(v) for v in header[3:7]), curves[int(header[0])])
            )
            index += 2
            continue
        index += 1
    return segments
