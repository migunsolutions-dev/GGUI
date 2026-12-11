"""Numeric OpenFOAM time-directory helpers for the Cylindrical–2D viewer."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
from typing import Iterable, List, Optional, Sequence, Tuple

_SKIP_DIR_NAMES = frozenset({"constant", "system", "postProcessing"})
LIVE_FOLLOW_LABEL = "Live"
TIME_ZERO_LABEL = "0"
_VIEW_LINK_NAMES = ("constant", "system")


def list_numeric_time_entries(case_dir: str) -> List[Tuple[float, str]]:
    """Return ``(numeric_value, directory_label)`` sorted numerically ascending.

    Skips ``constant``, ``system``, ``processor*``, ``postProcessing``, and any
    non-numeric directory names. Labels keep the on-disk spelling.
    """
    times: List[Tuple[float, str]] = []
    try:
        for name in os.listdir(case_dir):
            path = os.path.join(case_dir, name)
            if not os.path.isdir(path):
                continue
            if name in _SKIP_DIR_NAMES or name.startswith("processor"):
                continue
            try:
                tval = float(name)
            except ValueError:
                continue
            times.append((tval, name))
    except OSError:
        return []
    times.sort(key=lambda item: item[0])
    return times


def list_numeric_time_labels(case_dir: str) -> List[str]:
    return [label for _, label in list_numeric_time_entries(case_dir)]


def processor_rank_names(case_dir: str) -> List[str]:
    """``processor0``, ``processor1``, ... present as directories, rank order."""
    if not case_dir or not os.path.isdir(case_dir):
        return []
    found: List[str] = []
    try:
        names = os.listdir(case_dir)
    except OSError:
        return []
    for name in names:
        if not name.startswith("processor"):
            continue
        suffix = name[len("processor"):]
        if not suffix.isdigit():
            continue
        if os.path.isdir(os.path.join(case_dir, name)):
            found.append(name)
    found.sort(key=lambda name: int(name[len("processor"):]))
    return found


def decomposed_time_roots(case_dir: str) -> List[str]:
    """Per-rank directories, plus the collated ``processors`` directory when present."""
    roots = [os.path.join(case_dir, name) for name in processor_rank_names(case_dir)]
    collated = os.path.join(case_dir, "processors")
    if os.path.isdir(collated):
        roots.append(collated)
    return roots


def list_decomposed_time_entries(case_dir: str) -> List[Tuple[float, str]]:
    """Times written by a parallel run and not yet reconstructed.

    ``processor0`` is the reference rank. When that directory is absent the
    collated ``processors`` directory is used, which is what ``fileHandler
    collated`` writes.
    """
    ranks = processor_rank_names(case_dir)
    source = ""
    if "processor0" in ranks:
        source = os.path.join(case_dir, "processor0")
    elif os.path.isdir(os.path.join(case_dir, "processors")):
        source = os.path.join(case_dir, "processors")
    elif ranks:
        source = os.path.join(case_dir, ranks[0])
    if not source:
        return []
    times: List[Tuple[float, str]] = []
    try:
        for name in os.listdir(source):
            path = os.path.join(source, name)
            if not os.path.isdir(path):
                continue
            if name in _SKIP_DIR_NAMES or name.startswith("processor"):
                continue
            try:
                tval = float(name)
            except ValueError:
                continue
            times.append((tval, name))
    except OSError:
        return []
    times.sort(key=lambda item: item[0])
    return times


def _same_time(left: float, right: float) -> bool:
    scale = max(1.0, abs(left), abs(right))
    return abs(float(left) - float(right)) <= scale * 1e-9


def list_viewer_time_entries(case_dir: str) -> List[Tuple[float, str]]:
    """Case-root times plus newer parallel times the live viewer can show.

    A reconstructed folder keeps its exact spelling when the same instant
    also exists under ``processor*``. Parallel-only instants are appended.
    ``list_numeric_time_entries`` stays root-only so validation is unchanged.
    """
    entries = list(list_numeric_time_entries(case_dir))
    for tval, label in list_decomposed_time_entries(case_dir):
        if any(_same_time(tval, existing) for existing, _label in entries):
            continue
        entries.append((tval, label))
    entries.sort(key=lambda item: item[0])
    return entries


def decomposed_only_time(case_dir: str, time_label: str) -> bool:
    """True when ``time_label`` exists only under processor or collated directories."""
    label = str(time_label or "")
    if not label or not case_dir:
        return False
    if os.path.isdir(os.path.join(case_dir, label)):
        return False
    for root in decomposed_time_roots(case_dir):
        if os.path.isdir(os.path.join(root, label)):
            return True
    return False


DECOMPOSED_VIEW_MARKER = ".ggui_decomposed"


def prefer_decomposed_reader(case_dir: str) -> bool:
    """Read decomposed data when the newest finished time is still per-rank.

    Serial cases, and parallel cases after ``reconstructPar`` has caught up,
    stay on the reconstructed reader. A single-time view built from processor
    directories carries ``.ggui_decomposed`` so VTK does not look for a
    case-root time folder that was intentionally left out.
    """
    if not case_dir:
        return False
    if os.path.isfile(os.path.join(case_dir, DECOMPOSED_VIEW_MARKER)):
        return True
    proc_times = [tval for tval, _label in list_decomposed_time_entries(case_dir)]
    if not proc_times:
        return False
    root_times = [tval for tval, _label in list_numeric_time_entries(case_dir)]
    if not root_times:
        return True
    newest_proc = max(proc_times)
    newest_root = max(root_times)
    return newest_proc > newest_root and not _same_time(newest_proc, newest_root)


def _expose_decomposed_constant(case_dir: str, view_root: str) -> None:
    """Give VTK a case-root ``constant/`` before it scans the temp view.

    ``vtkPOpenFOAMReader`` opens ``constant/`` during ``UpdateInformation``
    even when the case type is decomposed. A missing directory is logged as
    ``Cannot open directory: .../constant/``.
    """
    dest = os.path.join(view_root, "constant")
    candidates = [os.path.join(case_dir, "constant")]
    candidates.extend(
        os.path.join(proc_root, "constant") for proc_root in decomposed_time_roots(case_dir)
    )
    with_mesh = [path for path in candidates if os.path.isdir(os.path.join(path, "polyMesh"))]
    fallback = [path for path in candidates if os.path.isdir(path)]
    for source in with_mesh + fallback:
        _materialize_directory(source, dest)
        return
    os.makedirs(dest, exist_ok=True)


def open_configured_foam_reader(foam_file: str, pv_module=None):
    """Open a PyVista reader with case type set before the first directory scan.

    A test double passed as ``pv_module`` is called normally so existing viewer
    tests can still skip VTK.
    """
    if pv_module is None:
        import pyvista as pv_module
    reader_cls = pv_module.POpenFOAMReader
    case_dir = os.path.dirname(os.path.abspath(foam_file))
    if not isinstance(reader_cls, type):
        return reader_cls(foam_file)
    decomposed = prefer_decomposed_reader(case_dir)
    try:
        reader = reader_cls.__new__(reader_cls)
        reader._reader = reader_cls._class_reader()
        reader._filename = None
        reader._progress_bar = False
        reader._progress_msg = None
        reader._BaseReader__directory = None
        vtk_reader = reader.reader
        decomposed_id = getattr(vtk_reader, "DECOMPOSED_CASE", 0)
        reconstructed_id = getattr(vtk_reader, "RECONSTRUCTED_CASE", 1)
        vtk_reader.SetCaseType(decomposed_id if decomposed else reconstructed_id)
        reader._set_defaults()
        reader.path = str(foam_file)
        reader._set_defaults_post()
        return reader
    except Exception:
        reader = reader_cls(foam_file)
        configure_openfoam_reader(reader, case_dir)
        return reader


def configure_openfoam_reader(reader, case_dir: str) -> None:
    """Point a VTK/PyVista OpenFOAM reader at decomposed or reconstructed data.

    PyVista does not expose case type. The wrapped ``vtkPOpenFOAMReader`` does.
    ``SetRefresh`` drops a scan that already happened under the default
    reconstructed case type.
    """
    vtk_reader = getattr(reader, "reader", reader)
    setter = getattr(vtk_reader, "SetCaseType", None)
    if not callable(setter):
        return
    decomposed = getattr(vtk_reader, "DECOMPOSED_CASE", 0)
    reconstructed = getattr(vtk_reader, "RECONSTRUCTED_CASE", 1)
    setter(decomposed if prefer_decomposed_reader(case_dir) else reconstructed)
    refresh = getattr(vtk_reader, "SetRefresh", None)
    if callable(refresh):
        try:
            refresh(True)
        except Exception:
            pass


def display_field_path(case_dir: str, time_label: str, field_name: str) -> str:
    """Closed-or-in-progress field file the viewer should watch for this time."""
    name = str(field_name or "p")
    label = str(time_label)
    root_path = os.path.join(case_dir, label, name)
    if os.path.isfile(root_path):
        return root_path
    for proc_root in decomposed_time_roots(case_dir):
        path = os.path.join(proc_root, label, name)
        if os.path.isfile(path):
            return path
    return root_path


def display_mesh_dir(case_dir: str, time_label: str) -> Optional[str]:
    """Mesh paired with ``time_label``, including a parallel-only time folder.

    Reconstructed times keep ``mesh_dir_for_display`` so a serial case still
    uses the case-root or constant mesh.
    """
    if not decomposed_only_time(case_dir, time_label):
        return mesh_dir_for_display(case_dir, time_label)
    label = str(time_label)
    for proc_root in decomposed_time_roots(case_dir):
        time_mesh = os.path.join(proc_root, label, "polyMesh")
        if os.path.isdir(time_mesh):
            return time_mesh if mesh_dir_complete(time_mesh) else None
        const_mesh = os.path.join(proc_root, "constant", "polyMesh")
        if mesh_dir_complete(const_mesh):
            return const_mesh
    constant_mesh = os.path.join(case_dir, "constant", "polyMesh")
    if mesh_dir_complete(constant_mesh):
        return constant_mesh
    return None


def pick_opening_time(entries: Sequence[Tuple[float, str]]) -> Tuple[str, float]:
    """Default viewer selection on case open: always prefer time ``0``."""
    for tval, label in entries:
        if tval == 0.0 or label == TIME_ZERO_LABEL:
            return label, float(tval)
    return TIME_ZERO_LABEL, 0.0


def opening_time_entry() -> Tuple[float, str]:
    """Hard-coded initial selection. Does not inspect the case directory."""
    return 0.0, TIME_ZERO_LABEL


def time_zero_dir(case_dir: str) -> str:
    return os.path.join(case_dir, TIME_ZERO_LABEL)


def poly_mesh_dir_for_time_zero(case_dir: str) -> Optional[str]:
    """Locate the mesh for time 0 without listing other time directories."""
    owner_zero = os.path.join(case_dir, TIME_ZERO_LABEL, "polyMesh", "owner")
    if os.path.isfile(owner_zero):
        return os.path.join(case_dir, TIME_ZERO_LABEL, "polyMesh")
    const_owner = os.path.join(case_dir, "constant", "polyMesh", "owner")
    if os.path.isfile(const_owner):
        return os.path.join(case_dir, "constant", "polyMesh")
    return None


def _link_directory(source: str, dest: str) -> None:
    """Point ``dest`` at ``source`` without copying. Original files are untouched."""
    source = os.path.abspath(source)
    dest = os.path.abspath(dest)
    if os.path.lexists(dest):
        return
    try:
        os.symlink(source, dest, target_is_directory=True)
        return
    except OSError:
        if os.name != "nt":
            raise
    completed = subprocess.run(
        ["cmd", "/c", "mklink", "/J", dest, source],
        capture_output=True,
        text=True,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if completed.returncode != 0 or not os.path.isdir(dest):
        detail = (completed.stderr or completed.stdout or "").strip()
        raise OSError(detail or f"failed to link {source!r} -> {dest!r}")


def _is_reparse_or_link(path: str) -> bool:
    if os.path.islink(path):
        return True
    try:
        attrs = int(getattr(os.lstat(path), "st_file_attributes", 0) or 0)
    except OSError:
        return False
    return bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _materialize_directory(source: str, dest: str) -> None:
    """Expose ``source`` at ``dest``. Copy when a junction cannot target WSL/UNC."""
    source = os.path.abspath(source)
    dest = os.path.abspath(dest)
    if os.path.lexists(dest):
        return
    try:
        _link_directory(source, dest)
        return
    except OSError:
        pass
    if not os.path.isdir(source):
        raise OSError(f"OpenFOAM case directory is not readable: {source}")
    shutil.copytree(source, dest)


def make_single_time_case_view(case_dir: str, time_label: str) -> str:
    """Temp case root that exposes only ``constant``, ``system``, and one time dir.

    VTK/OpenFOAM readers otherwise enumerate every saved time directory. Linking
    a single time keeps initial load independent of how many results exist.
    Windows junctions cannot point at ``\\\\wsl.localhost\\...``, so those
    cases are copied into a local temp tree that PyVista can open.
    A time that exists only under ``processor*`` is materialized as a
    decomposed view (each rank's mesh and that time) instead of pairing one
    rank's field with the full case-root mesh.
    The original case is not modified.
    """
    label = str(time_label or TIME_ZERO_LABEL)
    if decomposed_only_time(case_dir, label):
        return _make_decomposed_time_view(case_dir, label)
    root = tempfile.mkdtemp(prefix="ggui_of_tview_")
    try:
        for name in _VIEW_LINK_NAMES:
            source = os.path.join(case_dir, name)
            if os.path.isdir(source):
                _materialize_directory(source, os.path.join(root, name))
        source_time = os.path.join(case_dir, label)
        if os.path.isdir(source_time):
            _materialize_directory(source_time, os.path.join(root, label))
        with open(os.path.join(root, "case.foam"), "w", encoding="utf-8") as handle:
            handle.write("")
    except Exception:
        remove_single_time_case_view(root)
        raise
    return root


def _make_decomposed_time_view(case_dir: str, time_label: str) -> str:
    """Temp case whose processor directories hold one parallel time.

    VTK's decomposed reader stitches every rank. Copying only ``processor0``
    next to the full case mesh would show the wrong cell count.
    """
    root = tempfile.mkdtemp(prefix="ggui_of_tview_")
    try:
        system = os.path.join(case_dir, "system")
        if os.path.isdir(system):
            _materialize_directory(system, os.path.join(root, "system"))
        _expose_decomposed_constant(case_dir, root)
        copied = False
        for proc_root in decomposed_time_roots(case_dir):
            name = os.path.basename(proc_root)
            dest_proc = os.path.join(root, name)
            os.makedirs(dest_proc, exist_ok=True)
            const = os.path.join(proc_root, "constant")
            if os.path.isdir(const):
                _materialize_directory(const, os.path.join(dest_proc, "constant"))
            src_time = os.path.join(proc_root, time_label)
            if os.path.isdir(src_time):
                _materialize_directory(src_time, os.path.join(dest_proc, time_label))
                copied = True
        if not copied:
            raise OSError(f"parallel time directory {time_label!r} was not found")
        with open(os.path.join(root, DECOMPOSED_VIEW_MARKER), "w", encoding="utf-8") as handle:
            handle.write("decomposed\n")
        with open(os.path.join(root, "case.foam"), "w", encoding="utf-8") as handle:
            handle.write("")
    except Exception:
        remove_single_time_case_view(root)
        raise
    return root


def _unlink_view_entry(path: str) -> None:
    """Delete a temp-view entry without following a junction into the real case."""
    if _is_reparse_or_link(path):
        if os.path.isdir(path):
            os.rmdir(path)
        else:
            os.unlink(path)
        return
    if os.path.isdir(path):
        try:
            names = os.listdir(path)
        except OSError:
            names = []
        for name in names:
            _unlink_view_entry(os.path.join(path, name))
        os.rmdir(path)
        return
    os.unlink(path)


def remove_single_time_case_view(view_root: Optional[str]) -> None:
    """Drop a temp view. Never follow junctions/symlinks into the original case."""
    if not view_root or not os.path.isdir(view_root):
        return
    base = os.path.basename(os.path.normpath(view_root))
    if not base.startswith("ggui_of_tview_"):
        return
    try:
        for name in os.listdir(view_root):
            try:
                _unlink_view_entry(os.path.join(view_root, name))
            except OSError:
                pass
        os.rmdir(view_root)
    except OSError:
        pass


def match_reader_time_value(
    time_values: Iterable[float],
    target: float,
    *,
    rel_tol: float = 1e-9,
    abs_tol: float = 1e-15,
) -> Optional[float]:
    """Map a selected numeric time onto a PyVista/OpenFOAM reader time value."""
    values = [float(v) for v in time_values]
    if not values:
        return None
    best = min(values, key=lambda v: abs(v - float(target)))
    tol = max(abs_tol, abs(float(target)) * rel_tol, abs(best) * rel_tol)
    if abs(best - float(target)) <= tol:
        return best
    return None


def poly_mesh_dir_at_or_before(case_dir: str, time_value: float) -> Optional[str]:
    """Latest ``polyMesh`` at or before ``time_value``, else ``constant/polyMesh``."""
    best_time: Optional[float] = None
    best_path: Optional[str] = None
    try:
        for tval, name in list_numeric_time_entries(case_dir):
            if tval > float(time_value) + abs_tol_for(time_value):
                continue
            owner = os.path.join(case_dir, name, "polyMesh", "owner")
            if os.path.isfile(owner) and (best_time is None or tval >= best_time):
                best_time = tval
                best_path = os.path.join(case_dir, name, "polyMesh")
    except OSError:
        best_path = None
    if best_path is not None:
        return best_path
    const_owner = os.path.join(case_dir, "constant", "polyMesh", "owner")
    if os.path.isfile(const_owner):
        return os.path.join(case_dir, "constant", "polyMesh")
    return None


def abs_tol_for(time_value: float) -> float:
    return max(1e-15, abs(float(time_value)) * 1e-12)


_MESH_OBJECT_NAMES = ("points", "faces", "owner", "boundary")


def _closed_object_tail(tail: bytes) -> bool:
    """True when the object ends on ``)`` or ``}``, ignoring the OpenFOAM footer."""
    lines = []
    for raw in tail.decode("utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if line:
            lines.append(line)
    while lines and (lines[-1].startswith("//") or lines[-1].startswith("/*")):
        lines.pop()
    if not lines:
        return False
    return lines[-1][-1] in ")}"


def openfoam_object_complete(path: str) -> bool:
    """True when an OpenFOAM object exists and its write has closed.

    The FoamFile header sits after the C++ banner, and a finished file ends
    on ``)`` or ``}`` before the trailing separator banner. A file that is
    still being written has neither.
    """
    if not path or not os.path.isfile(path):
        return False
    try:
        size = os.path.getsize(path)
    except OSError:
        return False
    if size <= 0:
        return False
    try:
        with open(path, "rb") as stream:
            head = stream.read(4096)
            stream.seek(max(0, size - 400))
            tail = stream.read()
    except OSError:
        return False
    if b"FoamFile" not in head:
        return False
    return _closed_object_tail(tail)


def mesh_dir_complete(poly_mesh_dir: str) -> bool:
    if not poly_mesh_dir or not os.path.isdir(poly_mesh_dir):
        return False
    return all(
        openfoam_object_complete(os.path.join(poly_mesh_dir, name))
        for name in _MESH_OBJECT_NAMES
    )


def mesh_dir_for_display(case_dir: str, time_label: str) -> Optional[str]:
    """Mesh that belongs with ``time_label``.

    A time directory that contains ``polyMesh`` is an adaptive mesh for that
    time. An incomplete one is not replaced by the constant mesh, because the
    field at that time belongs to the new mesh.
    """
    time_mesh = os.path.join(case_dir, str(time_label), "polyMesh")
    if os.path.isdir(time_mesh):
        return time_mesh if mesh_dir_complete(time_mesh) else None
    constant_mesh = os.path.join(case_dir, "constant", "polyMesh")
    if mesh_dir_complete(constant_mesh):
        return constant_mesh
    return None


def frame_files_ready(case_dir: str, time_label: str, field_name: str) -> bool:
    """Mesh and the requested field are both closed for the same time.

    A parallel time that has not been reconstructed is ready when processor0
    (or the collated ``processors`` directory) has a closed field and mesh.
    """
    if not case_dir or not time_label:
        return False
    field_path = display_field_path(case_dir, time_label, field_name)
    if not openfoam_object_complete(field_path):
        return False
    if decomposed_only_time(case_dir, time_label):
        return display_mesh_dir(case_dir, time_label) is not None
    return mesh_dir_for_display(case_dir, time_label) is not None
