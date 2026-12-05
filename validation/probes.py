"""OpenFOAM probe/gauge readers for Validation. Qt-free copies of Time History parsers."""
from __future__ import annotations

import math
import os
import re
from typing import List, Optional, Sequence, Tuple

PROBE_FO = {"1d": "gauges1d", "2d": "probes2d", "3d": "probes3d"}
VALIDATION_FO = {"1d": "validationGauges1d", "2d": "validationGauges2d"}
EXISTING_1D_GRAPH_FO = "probes1d"
_PROBE_HEADER = re.compile(r"Probe\s+(\d+)\s+\(([^)]+)\)")


def probe_time_files(case_dir: str, fo_name: str, field: str) -> List[str]:
    """Every postProcessing/<fo>/<time>/<field> file, oldest time first."""
    root = os.path.join(case_dir or "", "postProcessing", fo_name)
    found: List[Tuple[float, str]] = []
    if not os.path.isdir(root):
        return []
    try:
        names = os.listdir(root)
    except OSError:
        return []
    for name in names:
        path = os.path.join(root, name, field)
        if not os.path.isfile(path):
            continue
        try:
            found.append((float(name), path))
        except ValueError:
            continue
    found.sort(key=lambda item: item[0])
    return [path for _time, path in found]


def merged_probe_history(
    case_dir: str, fo_name: str, field: str
) -> Tuple[List[str], List[float], List[List[float]]]:
    """Join probe time directories in order, dropping a repeated restart sample.

    OpenFOAM starts a new time directory when a run resumes. The new file
    begins at the restart time. A reader that opens only the newest directory
    drops the earlier history.
    """
    locations: List[str] = []
    times: List[float] = []
    columns: List[List[float]] = []
    last = None
    for path in probe_time_files(case_dir, fo_name, field):
        locs, part_times, part_columns = parse_probe_history(path)
        if locs and not any(locations):
            locations = locs
        for index, time_value in enumerate(part_times):
            if last is not None and time_value <= last:
                continue
            last = time_value
            times.append(time_value)
            width = max(len(columns), len(part_columns))
            while len(columns) < width:
                columns.append([float("nan")] * (len(times) - 1))
            for column_index in range(width):
                if column_index >= len(columns):
                    continue
                if column_index < len(part_columns) and index < len(part_columns[column_index]):
                    columns[column_index].append(part_columns[column_index][index])
                else:
                    columns[column_index].append(float("nan"))
    return locations, times, columns


def latest_probe_field_file(case_dir: str, fo_name: str, field: str) -> str:
    root = os.path.join(case_dir or "", "postProcessing", fo_name)
    if not os.path.isdir(root):
        return ""
    best_t = None
    best_path = ""
    try:
        names = os.listdir(root)
    except OSError:
        return ""
    for name in names:
        path = os.path.join(root, name, field)
        if not os.path.isfile(path):
            continue
        try:
            t = float(name)
        except ValueError:
            continue
        if best_t is None or t >= best_t:
            best_t = t
            best_path = path
    return best_path


def parse_probe_history(path: str) -> Tuple[List[str], List[float], List[List[float]]]:
    locations: List[str] = []
    times: List[float] = []
    columns: List[List[float]] = []
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
    except OSError:
        return locations, times, columns
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines = lines[:-1]
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            match = _PROBE_HEADER.search(line)
            if match:
                idx = int(match.group(1))
                while len(locations) <= idx:
                    locations.append("")
                locations[idx] = match.group(2).strip()
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            t = float(parts[0])
            values = [float(part) for part in parts[1:]]
        except ValueError:
            continue
        times.append(t)
        if not columns:
            columns = [[] for _ in values]
        if len(columns) < len(values):
            columns.extend([] for _ in range(len(values) - len(columns)))
        for index, value in enumerate(values):
            columns[index].append(value)
        for extra in columns[len(values) :]:
            extra.append(float("nan"))
    return locations, times, columns


def radii_from_locations(locations: Sequence[str], *, dim: str = "1d") -> List[Optional[float]]:
    """Cartesian probe header '(x y z)' → radius used as standoff for 1D/2D."""
    out: List[Optional[float]] = []
    for loc in locations:
        xyz = xyz_from_location(loc)
        if xyz is None:
            out.append(None)
            continue
        if dim == "1d":
            out.append(radial_distance(*xyz))
        else:
            out.append(abs(float(xyz[0])))
    return out


def radial_distance(x: float, y: float = 0.0, z: float = 0.0) -> float:
    """True spherical radius. Use for 1D wedge/spherical geometry, not x alone."""
    return math.sqrt(float(x) ** 2 + float(y) ** 2 + float(z) ** 2)


def xyz_from_location(location: str) -> Optional[Tuple[float, float, float]]:
    parts = str(location or "").replace(",", " ").split()
    if not parts:
        return None
    try:
        nums = [float(p) for p in parts[:3]]
    except ValueError:
        return None
    while len(nums) < 3:
        nums.append(0.0)
    return float(nums[0]), float(nums[1]), float(nums[2])


PROBE_MATCH_ABS_TOL = 1.0e-4
PROBE_MATCH_REL_TOL = 1.0e-5
PROBE_MISSING = "Probe is missing for this Validation Point; comparison is N/A."
PROBE_MISMATCH = "Probe location does not match the planned Validation Point; comparison is N/A."
# OpenFOAM GREAT / VGREAT are IEEE-finite (~1e300) but are unwritten sentinels.
UNPHYSICAL_PROBE_ABS = 1.0e20


def is_physical_probe_value(value: object) -> bool:
    """True for a usable probe sample; GREAT/NaN/Inf are missing data."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number) and abs(number) < UNPHYSICAL_PROBE_ABS


def match_probe_to_point(
    locations: Sequence[str],
    point_xyz: Tuple[float, float, float],
    *,
    abs_tol: float = PROBE_MATCH_ABS_TOL,
    rel_tol: float = PROBE_MATCH_REL_TOL,
) -> Tuple[Optional[int], str]:
    """Match a planned Validation Point to a probe header by coordinates, not index.

    Returns (column_index, reason). reason is empty on success.
    """
    target = (float(point_xyz[0]), float(point_xyz[1]), float(point_xyz[2]))
    hits: List[int] = []
    for index, loc in enumerate(locations):
        xyz = xyz_from_location(loc)
        if xyz is None:
            continue
        if _xyz_close(xyz, target, abs_tol=abs_tol, rel_tol=rel_tol):
            hits.append(index)
    if not hits:
        if not any(str(loc).strip() for loc in locations):
            return None, PROBE_MISSING
        return None, PROBE_MISMATCH
    if len(hits) > 1:
        return None, PROBE_MISMATCH
    return hits[0], ""


def _xyz_close(
    left: Tuple[float, float, float],
    right: Tuple[float, float, float],
    *,
    abs_tol: float,
    rel_tol: float,
) -> bool:
    for a, b in zip(left, right):
        scale = max(abs(float(a)), abs(float(b)), 1.0)
        if abs(float(a) - float(b)) > max(abs_tol, rel_tol * scale):
            return False
    return True


def series_for_index(
    times: Sequence[float], columns: Sequence[Sequence[float]], index: int
) -> Tuple[List[float], List[float]]:
    if index < 0 or index >= len(columns):
        return [], []
    values = list(columns[index])
    out_t: List[float] = []
    out_v: List[float] = []
    for t, v in zip(times, values):
        try:
            tf = float(t)
            vf = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(tf) and is_physical_probe_value(vf):
            out_t.append(tf)
            out_v.append(vf)
    return out_t, out_v


def peak_and_impulse(
    times: Sequence[float],
    pressure_pa: Sequence[float],
    impulse_pa_s: Optional[Sequence[float]] = None,
    *,
    p_atm: float = 101325.0,
) -> Tuple[Optional[float], Optional[float]]:
    """Peak overpressure (Pa) and last positive-phase impulse (Pa·s) if provided."""
    over = [float(p) - float(p_atm) for p in pressure_pa if is_physical_probe_value(p)]
    peak = max(over) if over else None
    impulse = None
    if impulse_pa_s:
        finite = [float(v) for v in impulse_pa_s if is_physical_probe_value(v)]
        if finite:
            impulse = finite[-1]
    return peak, impulse


def _centres_from_reader(case_dir: str, time_value: float):
    """Cell centres and pressure from the OpenFOAM reader when the case has no C file."""
    try:
        import pyvista as pv
    except Exception:
        return None, None
    foam = os.path.join(case_dir, "case.foam")
    if not os.path.isfile(foam):
        try:
            with open(foam, "w", encoding="utf-8") as handle:
                handle.write("")
        except OSError:
            return None, None
    try:
        reader = pv.POpenFOAMReader(foam)
        if not reader.time_values:
            return None, None
        chosen = min(reader.time_values, key=lambda item: abs(float(item) - time_value))
        if abs(float(chosen) - time_value) > 1e-8:
            return None, None
        reader.set_active_time_value(chosen)
        data = reader.read()
        mesh = data["internalMesh"] if isinstance(data, pv.MultiBlock) else data
        if mesh is None or "p" not in mesh.array_names:
            return None, None
        return mesh.cell_centers().points, mesh.get_array("p")
    except Exception:
        return None, None


def write_sampled_probes(case_dir: str) -> str:
    """Write probes3d/p from the saved cell fields when the solver did not write probes.

    3D AMR leaves the probe points in ggui_probes.json and does not run the
    probes function object. Each written time contributes the pressure of the
    nearest cell. An existing solver probe file is left unchanged.
    """
    import json

    import numpy as np

    from validation.spatial import list_saved_times, read_cell_centres, read_vol_field

    note_path = os.path.join(case_dir or "", "ggui_probes.json")
    if not os.path.isfile(note_path) or probe_time_files(case_dir, "probes3d", "p"):
        return ""
    try:
        with open(note_path, encoding="utf-8") as handle:
            note = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return ""
    points = note.get("probeLocations") or []
    if not points:
        return ""
    rows = []
    for time_value, label in list_saved_times(case_dir):
        centres = read_cell_centres(case_dir, label)
        pressure = read_vol_field(case_dir, label, "p")
        if centres is None or pressure is None:
            centres, pressure = _centres_from_reader(case_dir, float(time_value))
        if centres is None or pressure is None:
            continue
        count = min(len(centres), len(pressure))
        if count < 1:
            continue
        values = []
        xyz = np.asarray(centres[:count], dtype=float)
        for point in points:
            target = np.asarray(point, dtype=float)
            delta = xyz - target
            index = int(np.argmin(np.einsum("ij,ij->i", delta, delta)))
            values.append(float(pressure[index]))
        rows.append((float(time_value), values))
    if not rows:
        return ""
    directory = os.path.join(case_dir, "postProcessing", "probes3d", "0")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, "p")
    lines = []
    for index, point in enumerate(points):
        lines.append(
            f"# Probe {index} ({float(point[0]):.6g} {float(point[1]):.6g} {float(point[2]):.6g})"
        )
    lines.append("# Time" + "".join(f"{index:12d}" for index in range(len(points))))
    for time_value, values in rows:
        lines.append(f"{time_value:.12g}" + "".join(f"{value:16.6g}" for value in values))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def standoff_m(gauge_xyz: Tuple[float, float, float], charge_xyz: Tuple[float, float, float]) -> float:
    dx = float(gauge_xyz[0]) - float(charge_xyz[0])
    dy = float(gauge_xyz[1]) - float(charge_xyz[1])
    dz = float(gauge_xyz[2]) - float(charge_xyz[2])
    return math.sqrt(dx * dx + dy * dy + dz * dz)
