"""Lazy OpenFOAM spatial sampling for HOB and remap. No GUI imports."""
from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from openfoam_times_2d import list_numeric_time_entries

# In-memory only. Keyed by path + mtime + cell count so AMR times never reuse
# time-zero centres.
_CENTRE_CACHE: Dict[Tuple[str, float, int], np.ndarray] = {}
_POLY_CACHE: Dict[Tuple[str, float, int], List[np.ndarray]] = {}
_FIELD_CACHE: Dict[Tuple[str, float], np.ndarray] = {}

_FIELD_FALLBACKS = {
    "rho": ("rho", "rho.air"),
    "overpressure": ("overpressure", "pMax", "p"),
    "p": ("p",),
    "U": ("U",),
    "T": ("T",),
}

_INTERNAL = re.compile(
    r"internalField\s+nonuniform\s+List<(?:scalar|vector)>\s+(\d+)\s*\((.*?)\)\s*;",
    re.DOTALL,
)
_UNIFORM = re.compile(r"internalField\s+uniform\s+([^;]+);")
_REMAP_TIME = re.compile(r"^\s*time\s+([^;]+);", re.MULTILINE)
_REMAP_SOURCE = re.compile(r'^\s*sourceCase\s+"([^"]+)";', re.MULTILINE)


def list_saved_times(case_dir: str) -> List[Tuple[float, str]]:
    return list_numeric_time_entries(case_dir or "")


def read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def parse_internal_field(text: str) -> Optional[np.ndarray]:
    cut = text.find("\nboundaryField")
    if cut > 0:
        text = text[:cut]
    match = _UNIFORM.search(text)
    if match:
        parts = match.group(1).replace("(", " ").replace(")", " ").split()
        try:
            values = [float(p) for p in parts]
        except ValueError:
            return None
        return np.array(values, dtype=float)
    match = _INTERNAL.search(text)
    if not match:
        return None
    body = match.group(2)
    numbers = []
    for tok in body.replace("(", " ").replace(")", " ").split():
        try:
            numbers.append(float(tok))
        except ValueError:
            continue
    count = int(match.group(1))
    if not numbers:
        return None
    arr = np.array(numbers, dtype=float)
    if arr.size == count:
        return arr
    if count > 0 and arr.size % count == 0:
        return arr.reshape((count, arr.size // count))
    return None


def _mtime(path: str) -> float:
    try:
        return float(os.path.getmtime(path))
    except OSError:
        return -1.0


def read_vol_field(case_dir: str, time_label: str, name: str) -> Optional[np.ndarray]:
    path = os.path.join(case_dir, time_label, name)
    if not os.path.isfile(path):
        return None
    key = (os.path.normcase(os.path.abspath(path)), _mtime(path))
    cached = _FIELD_CACHE.get(key)
    if cached is not None:
        return cached
    data = parse_internal_field(read_text(path))
    if data is not None:
        _FIELD_CACHE[key] = data
    return data


def _c_from_file(path: str) -> Optional[np.ndarray]:
    if not os.path.isfile(path):
        return None
    data = parse_internal_field(read_text(path))
    if data is None or data.ndim != 2 or data.shape[1] < 2:
        return None
    if not np.all(np.isfinite(data[:, :2])):
        return None
    return data


def time_has_own_mesh(case_dir: str, time_label: str) -> bool:
    return os.path.isfile(os.path.join(case_dir, time_label, "polyMesh", "owner"))


def mesh_cell_count(case_dir: str, time_label: str) -> int:
    """Owner-based cell count for the mesh that owns this time."""
    paths = []
    if time_has_own_mesh(case_dir, time_label):
        paths.append(os.path.join(case_dir, time_label, "polyMesh", "owner"))
    paths.append(os.path.join(case_dir, "constant", "polyMesh", "owner"))
    for owner_path in paths:
        text = read_text(owner_path)
        if not text:
            continue
        nums = [int(tok) for tok in _foam_list_body(text).split() if tok]
        if nums:
            return int(max(nums)) + 1
    for c_path in (os.path.join(case_dir, time_label, "C"), os.path.join(case_dir, "0", "C")):
        data = _c_from_file(c_path)
        if data is not None:
            return int(data.shape[0])
    return 0


def _foam_list_body(text: str) -> str:
    start = text.find("(")
    end = text.rfind(")")
    if start < 0 or end <= start:
        return ""
    return text[start + 1 : end]


def _angle_hull(xy: np.ndarray) -> np.ndarray:
    if xy.shape[0] < 3:
        return xy
    uniq = np.unique(np.round(xy, 9), axis=0)
    if uniq.shape[0] < 3:
        return uniq
    centre = uniq.mean(axis=0)
    order = np.argsort(np.arctan2(uniq[:, 1] - centre[1], uniq[:, 0] - centre[0]))
    return uniq[order]


def cell_centres_from_poly_mesh(mesh_dir: str, n_cells: int) -> Optional[np.ndarray]:
    """Cell centres from owner/neighbour face averages. No writeCellCentres."""
    geom = _mesh_geometry(mesh_dir, n_cells)
    return None if geom is None else geom[0]


def cell_polygons_rz(case_dir: str, time_label: str, n_cells: int) -> List[np.ndarray]:
    """Meridional (r, z) polygons for the mesh that owns this time's field."""
    wanted = int(n_cells)
    if wanted <= 0:
        return []
    mesh_dir = ""
    if time_has_own_mesh(case_dir, time_label):
        mesh_dir = os.path.join(case_dir, time_label, "polyMesh")
    elif os.path.isfile(os.path.join(case_dir, "constant", "polyMesh", "owner")):
        mesh_dir = os.path.join(case_dir, "constant", "polyMesh")
    if not mesh_dir:
        return []
    geom = _mesh_geometry(mesh_dir, wanted)
    if geom is None:
        return []
    return geom[1]


def _mesh_geometry(mesh_dir: str, n_cells: int) -> Optional[Tuple[np.ndarray, List[np.ndarray]]]:
    if n_cells <= 0 or not mesh_dir:
        return None
    owner_path = os.path.join(mesh_dir, "owner")
    cache_key = (os.path.normcase(os.path.abspath(owner_path)), _mtime(owner_path), int(n_cells))
    cached_c = _CENTRE_CACHE.get(cache_key)
    cached_p = _POLY_CACHE.get(cache_key)
    if cached_c is not None and cached_p is not None:
        return cached_c, cached_p
    points_text = read_text(os.path.join(mesh_dir, "points"))
    faces_text = read_text(os.path.join(mesh_dir, "faces"))
    owner_text = read_text(owner_path)
    if not points_text or not faces_text or not owner_text:
        return None
    pts = [
        (float(a), float(b), float(c))
        for a, b, c in re.findall(
            r"\(\s*([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s*\)",
            _foam_list_body(points_text),
        )
    ]
    if not pts:
        return None
    points = np.asarray(pts, dtype=float)
    faces: List[np.ndarray] = []
    for match in re.finditer(r"\d+\s*\(([^)]+)\)", _foam_list_body(faces_text)):
        idx = [int(tok) for tok in match.group(1).split() if tok]
        if idx:
            faces.append(np.asarray(idx, dtype=int))
    owner_nums = [int(tok) for tok in _foam_list_body(owner_text).split() if tok]
    if not faces or not owner_nums or len(faces) != len(owner_nums):
        return None
    owner = np.asarray(owner_nums, dtype=int)
    n_owner = int(owner.max()) + 1 if owner.size else 0
    n = max(int(n_cells), n_owner)
    acc = np.zeros((n, 3), dtype=float)
    weight = np.zeros(n, dtype=float)
    n_pts = len(points)
    cell_ids: List[set] = [set() for _ in range(n)]

    def accumulate(cell: int, face_idx: int) -> None:
        if cell < 0 or cell >= n or face_idx < 0 or face_idx >= len(faces):
            return
        idx = faces[face_idx]
        if idx.size == 0 or int(idx.max()) >= n_pts:
            return
        acc[cell] += points[idx].mean(axis=0)
        weight[cell] += 1.0
        cell_ids[cell].update(int(v) for v in idx.tolist())

    for face_i, cell in enumerate(owner):
        accumulate(int(cell), face_i)
    neigh_text = read_text(os.path.join(mesh_dir, "neighbour"))
    if neigh_text:
        neigh_nums = [int(tok) for tok in _foam_list_body(neigh_text).split() if tok]
        for face_i, cell in enumerate(neigh_nums):
            accumulate(int(cell), face_i)
    if n_cells > n or not np.all(weight[:n_cells] > 0.0):
        return None
    centres = acc[:n_cells] / weight[:n_cells, None]
    if not np.all(np.isfinite(centres)):
        return None
    polys: List[np.ndarray] = []
    for cell in range(int(n_cells)):
        ids = [i for i in cell_ids[cell] if 0 <= i < n_pts]
        if len(ids) < 3:
            polys.append(np.zeros((0, 2), dtype=float))
            continue
        xyz = points[ids]
        xy = np.column_stack((np.hypot(xyz[:, 0], xyz[:, 2]), xyz[:, 1]))
        polys.append(_angle_hull(xy))
    _CENTRE_CACHE[cache_key] = centres
    _POLY_CACHE[cache_key] = polys
    return centres, polys


def read_cell_centres(
    case_dir: str,
    time_label: str,
    *,
    n_cells: Optional[int] = None,
) -> Optional[np.ndarray]:
    """Centres for the mesh that owns this time's field.

    Static meshes inherit 0/C or constant/polyMesh. A time with its own
    polyMesh never reuses time-zero centres.
    """
    wanted = int(n_cells) if n_cells is not None else 0

    def _ok(data: Optional[np.ndarray]) -> Optional[np.ndarray]:
        if data is None:
            return None
        if wanted and data.shape[0] != wanted:
            return None
        return data

    own = _ok(_c_from_file(os.path.join(case_dir, time_label, "C")))
    if own is not None:
        return own
    if time_has_own_mesh(case_dir, time_label):
        if wanted <= 0:
            return None
        return _ok(cell_centres_from_poly_mesh(os.path.join(case_dir, time_label, "polyMesh"), wanted))
    inherited = _ok(_c_from_file(os.path.join(case_dir, "0", "C")))
    if inherited is not None:
        return inherited
    inherited = _ok(_c_from_file(os.path.join(case_dir, "constant", "C")))
    if inherited is not None:
        return inherited
    if wanted <= 0:
        return None
    return _ok(cell_centres_from_poly_mesh(os.path.join(case_dir, "constant", "polyMesh"), wanted))


def case_p_atm(case_dir: str) -> float:
    meta_path = os.path.join(case_dir or "", "ggui_session_run.json")
    raw = read_text(meta_path)
    if raw:
        try:
            payload = json.loads(raw)
            value = float(payload.get("p_atm"))
            if np.isfinite(value) and value > 0.0:
                return value
        except (ValueError, TypeError, json.JSONDecodeError):
            pass
    return 101325.0


def remap_time_offset_s(case_dir: str) -> float:
    """Physical-time offset of a remapped initial state. Zero when not remapped."""
    for name in ("ggui_remap_handoff.json", "ggui_validation_sampling.json"):
        raw = read_text(os.path.join(case_dir or "", name))
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        geom = payload.get("actual_remap_geometry") if isinstance(payload, dict) else None
        blob = geom if isinstance(geom, dict) else payload
        if not isinstance(blob, dict):
            continue
        timing = blob.get("remap_timing") if isinstance(blob.get("remap_timing"), dict) else blob
        for key in ("physical_time_offset", "source_physical_time"):
            try:
                value = float(timing.get(key))
            except (TypeError, ValueError):
                continue
            if np.isfinite(value) and value >= 0.0:
                return value
    return 0.0


def axisymmetric_rz(
    centres: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Wedge convention: r = hypot(x, z_wedge), y ~ height."""
    pts = np.asarray(centres, dtype=float)
    x = pts[:, 0]
    z_h = pts[:, 1]
    z_w = pts[:, 2] if pts.shape[1] > 2 else 0.0
    return np.hypot(x, z_w), z_h


def structured_cell_edges(r2: np.ndarray, z2: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Vertex coordinates for pcolormesh(shading='flat') from cell-centre (nz, nr) arrays."""
    r_c = np.asarray(r2[0, :], dtype=float)
    z_c = np.asarray(z2[:, 0], dtype=float)

    def _edges(centres: np.ndarray) -> np.ndarray:
        n = int(centres.size)
        edges = np.empty(n + 1, dtype=float)
        if n == 0:
            return edges
        if n == 1:
            edges[0] = float(centres[0]) - 0.5
            edges[1] = float(centres[0]) + 0.5
            return edges
        delta = np.diff(centres)
        edges[1:-1] = 0.5 * (centres[:-1] + centres[1:])
        edges[0] = centres[0] - 0.5 * delta[0]
        edges[-1] = centres[-1] + 0.5 * delta[-1]
        return edges

    return np.meshgrid(_edges(r_c), _edges(z_c))


def load_pressure_rz(
    case_dir: str,
    time_label: str,
    field: str = "p",
    *,
    plane: str = "axisymmetric",
    origin: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    p_atm: Optional[float] = None,
) -> Tuple[Optional[np.ndarray], Optional[np.ndarray], Optional[np.ndarray], str]:
    wanted = str(field or "p")
    values = None
    resolved = wanted
    derived_overpressure = wanted in ("overpressure", "pMax", "peak")
    for name in _FIELD_FALLBACKS.get(wanted, (wanted,)):
        values = read_vol_field(case_dir, time_label, name)
        if values is not None:
            resolved = name
            break
    if values is None:
        return None, None, None, f"Field {wanted} is not available at time {time_label}."
    if derived_overpressure and resolved == "p":
        derived_overpressure = True
    elif wanted in ("overpressure", "pMax", "peak") and resolved != "p":
        derived_overpressure = False
    if np.asarray(values).size <= 1:
        n_mesh = mesh_cell_count(case_dir, time_label)
        if n_mesh > 1:
            values = np.full(n_mesh, float(np.asarray(values).reshape(-1)[0]), dtype=float)
    n_field = int(values.shape[0] if values.ndim else 0)
    centres = read_cell_centres(case_dir, time_label, n_cells=n_field)
    if centres is None:
        if time_has_own_mesh(case_dir, time_label):
            return (
                None,
                None,
                None,
                "Mesh at this time does not match a usable cell-centre field; "
                "refusing to plot an older mesh as the selected time.",
            )
        return None, None, None, "Cell centres (C) are not available; cannot place the spatial field."
    if centres.shape[0] != n_field:
        return (
            None,
            None,
            None,
            f"Cell-centre count {centres.shape[0]} does not match field {wanted} "
            f"({n_field} cells) at time {time_label}.",
        )
    if values.ndim > 1:
        p = np.linalg.norm(values, axis=1)
    else:
        p = np.asarray(values, dtype=float)
    if derived_overpressure:
        atm = float(p_atm) if p_atm is not None and np.isfinite(p_atm) else case_p_atm(case_dir)
        p = p - atm
    pts = centres
    kind = str(plane or "axisymmetric").strip().upper()
    if kind in ("", "AXISYMMETRIC", "2D"):
        r, z = axisymmetric_rz(pts)
        return r, z, p, ""
    if pts.shape[1] < 3:
        return None, None, None, "3D cell centres are required for an X-Z or Y-Z section."
    ox, oy, oz = (float(origin[0]), float(origin[1]), float(origin[2]))
    if kind in ("X-Z", "XZ"):
        axis = pts[:, 1]
        target = oy
        r = pts[:, 0]
        z = pts[:, 2]
    elif kind in ("Y-Z", "YZ"):
        axis = pts[:, 0]
        target = ox
        r = pts[:, 1]
        z = pts[:, 2]
    else:
        return None, None, None, "Only X-Z and Y-Z sections are supported."
    layers = np.unique(np.round(axis, 8))
    if layers.size == 0:
        return None, None, None, f"No cells lie on the {kind} section through the charge centre."
    layer = float(layers[np.argmin(np.abs(layers - target))])
    spacing = float(np.median(np.diff(layers))) if layers.size > 1 else 0.0
    mask = np.abs(axis - layer) <= max(0.26 * max(spacing, 0.0), 1e-9)
    if not np.any(mask):
        return None, None, None, f"No cells lie on the {kind} section through the charge centre."
    return r[mask], z[mask], p[mask], ""


def parse_remap2d_ggui(path: str) -> Dict[str, str]:
    text = read_text(path)
    out: Dict[str, str] = {}
    match = _REMAP_TIME.search(text)
    if match:
        out["time"] = match.group(1).strip()
    match = _REMAP_SOURCE.search(text)
    if match:
        out["sourceCase"] = match.group(1).strip()
    return out


def radial_distance_xyz(x: float, y: float = 0.0, z: float = 0.0) -> float:
    return float(np.sqrt(float(x) ** 2 + float(y) ** 2 + float(z) ** 2))


def spherical_radii(centres: np.ndarray) -> np.ndarray:
    """True radial distance sqrt(x^2+y^2+z^2) for a spherical/wedge 1D mesh."""
    pts = np.asarray(centres, dtype=float)
    if pts.ndim == 1:
        return np.abs(pts)
    n = pts.shape[1]
    if n >= 3:
        return np.sqrt(pts[:, 0] ** 2 + pts[:, 1] ** 2 + pts[:, 2] ** 2)
    if n == 2:
        return np.sqrt(pts[:, 0] ** 2 + pts[:, 1] ** 2)
    return np.abs(pts[:, 0])


def physical_radius_from_centre(
    centres: np.ndarray,
    charge_centre: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> np.ndarray:
    """Euclidean R from the charge centre. Not cylindrical x and not storage order."""
    pts = np.asarray(centres, dtype=float)
    cx, cy, cz = (float(charge_centre[0]), float(charge_centre[1]), float(charge_centre[2]))
    if pts.ndim == 1:
        return np.abs(pts - cx)
    dx = pts[:, 0] - cx
    dy = pts[:, 1] - cy if pts.shape[1] > 1 else 0.0
    dz = pts[:, 2] - cz if pts.shape[1] > 2 else 0.0
    return np.sqrt(dx * dx + dy * dy + dz * dz)


def read_1d_profile(
    case_dir: str, time_label: str, field: str, *, geometry: str = "spherical_1d"
) -> Tuple[np.ndarray, np.ndarray]:
    """Return (r, values). 1D wedge/spherical uses sqrt(x^2+y^2+z^2), not x alone."""
    values = read_vol_field(case_dir, time_label, field)
    centres = read_cell_centres(case_dir, time_label)
    if values is None:
        return np.array([]), np.array([])
    if values.ndim > 1:
        if field.upper() == "U" or values.shape[1] >= 3:
            # Radial velocity in 1D is the x-component.
            values = values[:, 0]
        else:
            values = np.linalg.norm(values, axis=1)
    if centres is None:
        r = np.arange(values.size, dtype=float) + 0.5
        return r, np.asarray(values, dtype=float)
    pts = np.asarray(centres[: values.size], dtype=float)
    kind = str(geometry or "spherical_1d").strip().lower()
    if kind in ("axisymmetric_2d", "cylindrical", "2d"):
        r = np.abs(pts[:, 0]) if pts.ndim == 2 else np.abs(pts)
    else:
        r = spherical_radii(pts)
    return r, np.asarray(values[: r.size], dtype=float)


def first_initialized_time(case_dir: str) -> Optional[str]:
    times = list_saved_times(case_dir)
    if not times:
        return None
    for value, label in times:
        if value == 0.0 or label == "0":
            return label
    return times[0][1]
