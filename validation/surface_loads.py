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


@dataclass(frozen=True)
class PatchLoad:
    """One face of a wall, reduced over the written times."""

    peak_gauge_pa: float
    impulse_pa_s: float
    truncated: bool


def reduce_pressure_history(
    times: Sequence[float],
    pressure_pa: Sequence[float],
    p_atm: float,
) -> PatchLoad:
    """Peak gauge pressure and the positive-phase impulse through the written record.

    The impulse is the trapezium integral of gauge pressure while it is above
    the atmosphere. ``truncated`` is true when the last sample is still above
    the atmosphere, so the record does not contain the end of the positive phase.
    """
    order = np.argsort(np.asarray(times, dtype=float))
    clock = np.asarray(times, dtype=float)[order]
    pressure = np.asarray(pressure_pa, dtype=float)[order]
    if clock.size == 0 or clock.size != pressure.size or not np.all(np.isfinite(clock)):
        raise ValueError("a pressure history needs finite times")
    if not np.all(np.isfinite(pressure)):
        raise ValueError("a pressure history needs finite pressures")
    gauge = pressure - float(p_atm)
    impulse = 0.0
    for index in range(clock.size - 1):
        step = float(clock[index + 1] - clock[index])
        if step < 0.0:
            raise ValueError("pressure times are not increasing")
        left = max(float(gauge[index]), 0.0)
        right = max(float(gauge[index + 1]), 0.0)
        impulse += 0.5 * (left + right) * step
    return PatchLoad(
        peak_gauge_pa=float(np.max(gauge)),
        impulse_pa_s=float(impulse),
        truncated=bool(float(gauge[-1]) > 0.0),
    )


def _patch_block(text: str, patch: str) -> str:
    import re

    match = re.search(rf"(?m)^[ \t]*{re.escape(patch)}[ \t]*\n[ \t]*\{{", text)
    if match is None:
        return ""
    depth = 1
    cursor = match.end()
    while cursor < len(text) and depth:
        if text[cursor] == "{":
            depth += 1
        elif text[cursor] == "}":
            depth -= 1
        cursor += 1
    return text[match.end() : cursor - 1]


def read_patch_scalar(text: str, patch: str) -> Optional[np.ndarray]:
    """Face values of one boundary patch. None when the patch is absent."""
    import re

    block = _patch_block(text, patch)
    if not block:
        return None
    listed = re.search(
        r"nonuniform\s+List<scalar>\s+(\d+)\s*\((.*?)\)",
        block,
        re.DOTALL,
    )
    if listed is not None:
        count = int(listed.group(1))
        values = np.fromstring(listed.group(2), sep=" ")
        if values.size != count:
            return None
        return values
    uniform = re.search(r"(?<![A-Za-z])value\s+uniform\s+([^;]+);", block)
    if uniform is None:
        return None
    try:
        value = float(uniform.group(1).split()[0])
    except ValueError:
        return None
    return np.array([value], dtype=float)


def patch_type(text: str, patch: str) -> str:
    import re

    block = _patch_block(text, patch)
    match = re.search(r"type\s+([A-Za-z_][A-Za-z0-9_]*)\s*;", block)
    return match.group(1) if match else ""


def reflecting_wall(velocity_type: str) -> bool:
    """A slip or no-slip wall reflects. A transmitting face does not."""
    return velocity_type.strip().lower() in {"slip", "noslip", "fixedvalue"}


def patch_pressure_series(case_dir: str, patch: str):
    """Written boundary pressure for one patch, oldest time first.

    Returns times, an array shaped (time, face), and the velocity patch type.
    Faces keep the order written in the field file. A time whose face count
    differs from the first sample is omitted.
    """
    import os

    from validation.spatial import list_saved_times, read_text

    samples = []
    for time_value, label in list_saved_times(case_dir):
        path = os.path.join(case_dir, label, "p")
        if not os.path.isfile(path):
            continue
        values = read_patch_scalar(read_text(path), patch)
        if values is None or values.size == 0:
            continue
        samples.append((float(time_value), values))
    width = 0
    for _time_value, values in samples:
        if values.size > width:
            width = int(values.size)
    times: List[float] = []
    rows: List[np.ndarray] = []
    for time_value, values in samples:
        if values.size == 1 and width > 1:
            values = np.full(width, float(values[0]))
        if int(values.size) != width:
            continue
        times.append(time_value)
        rows.append(values)
    velocity = ""
    for label in ("0", "0.orig"):
        path = os.path.join(case_dir, label, "U")
        if os.path.isfile(path):
            velocity = patch_type(read_text(path), patch)
            break
    if not rows:
        return [], np.zeros((0, 0)), velocity
    return times, np.vstack(rows), velocity


def reduce_patch(
    times: Sequence[float],
    pressure_pa: np.ndarray,
    p_atm: float,
) -> List[PatchLoad]:
    if pressure_pa.ndim != 2 or pressure_pa.shape[0] != len(times):
        raise ValueError("pressure must be one row per written time")
    return [
        reduce_pressure_history(times, pressure_pa[:, face], p_atm)
        for face in range(pressure_pa.shape[1])
    ]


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
