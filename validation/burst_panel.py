"""Dictionary text for an internal panel using the installed blastFoam burst model.

The installed pressure model (blastFoam burstModels::pressure) bursts a coupled
patch when the value it reads exceeds ``pBurst``. With ``useDelta no`` that
value is the larger of the two side pressures. With ``useDelta yes`` it is the
magnitude of their difference. ``pRef`` is stored by the model and is not
subtracted in the comparison, so this writer does not call the criterion an
overpressure and does not emit ``pRef``.
"""
from __future__ import annotations


def criterion_description(*, use_delta: bool) -> str:
    if use_delta:
        return (
            "Pressure difference. The panel opens when the magnitude of the "
            "pressure jump across it exceeds pBurst. pRef is not subtracted."
        )
    return (
        "Pressure. The panel opens when the larger of the two side pressures "
        "exceeds pBurst. This is not a pressure difference, and pRef is not subtracted."
    )


def create_baffles_dict(
    *,
    zone_name: str,
    p_burst_pa: float,
    partial_burst: bool,
    use_delta: bool,
) -> str:
    if not zone_name or any(ch.isspace() for ch in zone_name):
        raise ValueError("The panel zone name must be one word")
    if not (p_burst_pa > 0.0):
        raise ValueError("pBurst must be a positive pressure in pascals")
    partial = "yes" if partial_burst else "no"
    delta = "yes" if use_delta else "no"
    return "\n".join(
        [
            "internalFacesOnly true;",
            "baffles",
            "{",
            f"    {zone_name}",
            "    {",
            "        type        faceZone;",
            f"        zoneName    {zone_name};",
            "        patchPairs",
            "        {",
            "            type            burstCyclicAMI;",
            "            burstModel      pressure;",
            f"            partialBurst    {partial};",
            f"            pBurst          {p_burst_pa:.8g};",
            f"            useDelta        {delta};",
            "        }",
            "    }",
            "}",
            "",
        ]
    )


def relief_plane(min_point, max_point, cell_size: float) -> float:
    """An internal face plane on the blockMesh grid, outside the middle of the domain."""
    xmin = float(min_point[0])
    xmax = float(max_point[0])
    cell = max(float(cell_size), 1e-9)
    steps = max(1, int(round(0.75 * max(xmax - xmin, cell) / cell)))
    plane = xmin + steps * cell
    if plane >= xmax - 0.5 * cell:
        plane = xmin + max(1, steps - 1) * cell
    return plane


def topo_set_dict(*, zone_name: str, box) -> str:
    x0, y0, z0, x1, y1, z1 = (float(v) for v in box)
    return "\n".join(
        [
            "actions",
            "(",
            "    {",
            "        name    reliefFaces;",
            "        type    faceSet;",
            "        action  new;",
            "        source  boxToFace;",
            "        sourceInfo",
            "        {",
            f"            box ({x0:.8g} {y0:.8g} {z0:.8g}) ({x1:.8g} {y1:.8g} {z1:.8g});",
            "        }",
            "    }",
            "    {",
            f"        name    {zone_name};",
            "        type    faceZoneSet;",
            "        action  new;",
            "        source  setToFaceZone;",
            "        sourceInfo",
            "        {",
            "            faceSet reliefFaces;",
            "        }",
            "    }",
            ");",
            "",
        ]
    )


def add_relief_boundary_fields(case_dir: str, master: str = "relief_master", slave: str = "relief_slave") -> int:
    """Give the burst patches a field entry. createBaffles adds the faces and leaves the fields for us."""
    import os

    def entry(field_name: str) -> str:
        # While the panel is intact it is a wall: slip for velocity, zeroGradient for scalars.
        intact = "slip" if field_name == "U" else "zeroGradient"
        block = (
            "    {{\n        type            burstCyclicAMI;\n        intactPatch\n"
            "        {{\n            type            {intact};\n        }}\n    }}\n"
        ).format(intact=intact)
        return f"    {master}\n" + block + f"    {slave}\n" + block
    written = 0
    for folder in ("0", "0.orig"):
        root = os.path.join(case_dir, folder)
        if not os.path.isdir(root):
            continue
        for name in os.listdir(root):
            path = os.path.join(root, name)
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            if "boundaryField" not in text or master in text:
                continue
            stripped = text.rstrip()
            close = stripped.rfind("}")
            if close < 0:
                continue
            updated = stripped[:close] + "\n" + entry(name) + "}\n"
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(updated)
            written += 1
    return written


def first_opening(samples, p_atm: float, rise_pa: float = 5000.0):
    """First written time at which the downstream pressure has risen. None means it stayed closed."""
    for time, pressure in samples:
        if pressure is None:
            continue
        if float(pressure) - float(p_atm) > float(rise_pa):
            return float(time)
    return None


def relief_side_points(min_point, max_point, cell_size: float):
    """Cell centres one base cell upstream and downstream of the panel centre."""
    cell = max(float(cell_size), 1e-9)
    plane = relief_plane(min_point, max_point, cell)
    mid_y = 0.5 * (float(min_point[1]) + float(max_point[1]))
    mid_z = 0.5 * (float(min_point[2]) + float(max_point[2]))
    return {
        "plane": plane,
        "upstream": (plane - cell, mid_y, mid_z),
        "downstream": (plane + cell, mid_y, mid_z),
    }


def criterion_value(upstream: float, downstream: float, *, use_delta: bool) -> float:
    """The value the installed pressure model compares with pBurst. pRef is not subtracted."""
    if use_delta:
        return abs(float(upstream) - float(downstream))
    return max(float(upstream), float(downstream))


def first_criterion_time(samples, p_burst: float, *, use_delta: bool):
    """First written sample at which the panel criterion is true.

    ``samples`` is ``(time, upstream pressure, downstream pressure)`` at the
    cells on the two sides of the panel. None means every sample stayed at or
    below pBurst. A rise at a gauge that is not one of those cells is not used.
    """
    for time, upstream, downstream in samples:
        if upstream is None or downstream is None:
            continue
        if criterion_value(upstream, downstream, use_delta=use_delta) > float(p_burst):
            return float(time)
    return None


def recorded_opening(case_dir: str):
    """Read the relief note and the written pressure field. Returns (time, label) or None."""
    import json
    import os

    note_path = os.path.join(case_dir or "", "ggui_relief.json")
    if not os.path.isfile(note_path):
        return None
    with open(note_path, encoding="utf-8") as handle:
        note = json.load(handle)
    cache_path = os.path.join(case_dir, "ggui_relief_opening.json")
    if os.path.isfile(cache_path) and os.path.getmtime(cache_path) >= os.path.getmtime(note_path):
        with open(cache_path, encoding="utf-8") as handle:
            cached = json.load(handle)
        if cached.get("time_s") is not None and cached.get("criterion") == "pBurst":
            return float(cached["time_s"]), "Panel opened"
    opened, evidence = _criterion_from_case(case_dir, note)
    if opened is None:
        return None
    with open(cache_path, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "time_s": opened,
                "criterion": "pBurst",
                "pBurst_Pa": note.get("pBurst_Pa"),
                "useDelta": bool(note.get("useDelta")),
                "evidence": evidence,
            },
            handle,
            indent=2,
        )
        handle.write("\n")
    return opened, "Panel opened"


def _criterion_from_case(case_dir: str, note: dict):
    """Opening time from the two cells named in the relief note.

    The installed model compares pBurst with the pressures on the two sides of
    each panel face. The note names the cell centres at the middle of the
    panel. A probe or written cell that is not one of those two points is not
    the opening time.
    """
    upstream = note.get("upstream")
    downstream = note.get("downstream")
    if not upstream or not downstream:
        return None, ""
    p_burst = note.get("pBurst_Pa")
    if not p_burst or float(p_burst) <= 0.0:
        return None, ""
    use_delta = bool(note.get("useDelta"))
    samples = _side_probe_samples(case_dir, upstream, downstream)
    source = "probe"
    if not samples:
        samples = _side_field_samples(case_dir, upstream, downstream)
        source = "written cell"
    opened = first_criterion_time(samples, float(p_burst), use_delta=use_delta)
    if opened is None:
        return None, ""
    kind = "pressure jump" if use_delta else "larger side pressure"
    return opened, (
        f"first {source} sample at the panel centre where the {kind} exceeds "
        f"pBurst ({float(p_burst):.6g} Pa). pRef is not subtracted."
    )


def _nearest_column(locations, columns, point, tolerance: float):
    import numpy as np

    target = np.asarray(point, dtype=float)
    best = None
    best_distance = tolerance
    for index, raw in enumerate(locations):
        coords = np.fromstring(str(raw).replace("(", " ").replace(")", " "), sep=" ")
        if coords.size < 3:
            continue
        distance = float(np.linalg.norm(coords[:3] - target))
        if distance <= best_distance:
            best = index
            best_distance = distance
    if best is None or best >= len(columns):
        return None
    return columns[best]


def _side_probe_samples(case_dir: str, upstream, downstream):
    try:
        from validation.probes import merged_probe_history

        locations, times, columns = merged_probe_history(case_dir, "probes3d", "p")
    except Exception:
        return []
    if not times or not columns:
        return []
    tolerance = 0.49 * abs(float(downstream[0]) - float(upstream[0]))
    if tolerance <= 0.0:
        tolerance = 1e-6
    up = _nearest_column(locations, columns, upstream, tolerance)
    down = _nearest_column(locations, columns, downstream, tolerance)
    if up is None or down is None:
        return []
    return list(zip(times, up, down))


def _side_field_samples(case_dir: str, upstream, downstream):
    import os

    import numpy as np

    from validation.spatial import read_cell_centres, read_vol_field

    labels = []
    for name in os.listdir(case_dir):
        try:
            labels.append((float(name), name))
        except ValueError:
            continue
    labels.sort()
    samples = []
    targets = (np.asarray(upstream, dtype=float), np.asarray(downstream, dtype=float))
    for time, label in labels:
        centres = read_cell_centres(case_dir, label)
        values = read_vol_field(case_dir, label, "p")
        if centres is None or values is None:
            continue
        count = min(len(centres), len(values))
        if count < 1:
            continue
        found = []
        for target in targets:
            delta = np.asarray(centres[:count], dtype=float) - target
            distance = np.einsum("ij,ij->i", delta, delta)
            index = int(np.argmin(distance))
            if float(distance[index]) > (0.75 * abs(float(downstream[0]) - float(upstream[0]))) ** 2:
                found = []
                break
            found.append(float(values[index]))
        if len(found) == 2:
            samples.append((time, found[0], found[1]))
    return samples


def _probe_samples(case_dir: str):
    """Downstream probe written by the solver, used when the cell-centre field is not available."""
    try:
        from validation.probes import merged_probe_history

        _locations, times, columns = merged_probe_history(case_dir, "probes3d", "p")
    except Exception:
        return []
    if not times or not columns:
        return []
    return list(zip(times, columns[-1]))


def _downstream_samples(case_dir: str, point):
    import os

    import numpy as np

    from validation.spatial import read_cell_centres, read_vol_field

    if not point or len(point) != 3:
        return []
    target = np.asarray(point, dtype=float)
    labels = []
    for name in os.listdir(case_dir):
        try:
            labels.append((float(name), name))
        except ValueError:
            continue
    labels.sort()
    samples = []
    for time, label in labels:
        centres = read_cell_centres(case_dir, label)
        values = read_vol_field(case_dir, label, "p")
        if centres is None or values is None:
            continue
        count = min(len(centres), len(values))
        if count < 1:
            continue
        delta = np.asarray(centres[:count], dtype=float) - target
        index = int(np.argmin(np.einsum("ij,ij->i", delta, delta)))
        samples.append((time, float(values[index])))
    return samples
