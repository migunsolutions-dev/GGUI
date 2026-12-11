"""Probe function-object text for 1D, 2D, and 3D.

Field lists are written as the caller supplies them. 3D keeps the raw
``probe_fields`` tuple. When 3D AMR is on, the function object is omitted and
the generator writes ``ggui_probes.json`` from the returned record, because
``probes::updateMesh`` aborts during unrefine.
"""

from __future__ import annotations

import os
from typing import Optional, Sequence, Tuple

# Same sentence the 3D generator wrote into ggui_probes.json.
AMR_PROBE_OMISSION_REASON = (
    "3D AMR does not run the probes function object. "
    "probes::updateMesh builds a cell tree during unrefine and the "
    "installed solver aborts there. The points are sampled from the "
    "written pressure field after the run."
)


def probes_block_1d(
    locations: Sequence[Tuple[float, float, float]],
    fields_txt: str,
    write_interval: int,
) -> str:
    """``probes1d`` block. Coordinates use ``.12g``. No leading newline."""
    points = [
        f"            ({x:.12g} {y:.12g} {z:.12g})" for x, y, z in locations
    ]
    joined = os.linesep.join(points)
    return (
        "    probes1d\n"
        "    {\n"
        "        type            probes;\n"
        '        libs            ("libfieldFunctionObjects.so");\n'
        f"        fields          ({fields_txt});\n"
        "        writeControl    timeStep;\n"
        f"        writeInterval   {write_interval};\n"
        f"        probeLocations  ( {joined} );\n"
        "    }\n"
    )


def gauges_block_1d(
    locations: Sequence[Tuple[float, float, float]],
    fields_txt: str,
    write_interval: int,
) -> str:
    """``gauges1d`` block, or ``\"\"`` when there are no gauge points.

    Coordinates use ``.6g``. The block starts with a newline.
    """
    if not locations:
        return ""
    points = [
        f"            ({x:.6g} {y:.6g} {z:.6g})" for x, y, z in locations
    ]
    joined = os.linesep.join(points)
    return (
        "\n"
        "    gauges1d\n"
        "    {\n"
        "        type            probes;\n"
        '        libs            ("libfieldFunctionObjects.so");\n'
        f"        fields          ({fields_txt});\n"
        "        writeControl    timeStep;\n"
        f"        writeInterval   {write_interval};\n"
        f"        probeLocations  ( {joined} );\n"
        "    }\n"
    )


def watchdog_block_1d(point: Tuple[float, float, float]) -> str:
    """``watchdog_probe`` block. The point uses ``.6g``."""
    x, y, z = point
    location = f"            ({x:.6g} {y:.6g} {z:.6g})"
    return (
        "\n"
        "    watchdog_probe\n"
        "    {\n"
        "        type            probes;\n"
        '        libs            ("libfieldFunctionObjects.so");\n'
        "        fields          (p);\n"
        "        writeControl    timeStep;\n"
        "        writeInterval   1;\n"
        f"        probeLocations  ( {location} );\n"
        "    }\n"
    )


def probes_block_2d(
    locations: Sequence[Tuple[float, float]],
    fields: Sequence[str],
) -> str:
    """``probes2d`` block, or ``\"\"`` when there are no probes.

    ``(radius, height)`` pairs are written at ``z = 0`` with ``.12g``.
    ``refineProbes`` is not a function object and is not emitted here.
    """
    if not locations:
        return ""
    points = [
        f"            ({radius:.12g} {height:.12g} 0)"
        for radius, height in locations
    ]
    joined = os.linesep.join(points)
    return (
        "\n"
        "    probes2d\n"
        "    {\n"
        "        type probes;\n"
        '        libs ("libfieldFunctionObjects.so");\n'
        f"        fields ({' '.join(fields)});\n"
        "        writeControl timeStep;\n"
        "        writeInterval 1;\n"
        "        probeLocations\n"
        "        (\n"
        f"{joined}\n"
        "        );\n"
        "    }\n"
    )


def probes_block_3d(
    probe_points: Sequence[Sequence[float]],
    probe_fields: Sequence[str],
    *,
    amr: bool,
) -> Tuple[str, Optional[dict]]:
    """Return ``(function-object text, ggui_probes.json record or None)``.

    AMR with at least one point returns ``(\"\", record)`` and no function
    object. The record keeps the original point values, not the ``.10g`` text
    used in the function object.
    """
    points = tuple(probe_points or ())
    if amr and points:
        record = {
            "probeLocations": [list(pt) for pt in points],
            "reason": AMR_PROBE_OMISSION_REASON,
        }
        return "", record
    if not points:
        return "", None
    loc_lines = "\n".join(
        f"            ({float(pt[0]):.10g} {float(pt[1]):.10g} {float(pt[2]):.10g})"
        for pt in points
    )
    block = (
        "    probes3d\n    {\n"
        "        type            probes;\n"
        '        libs            ("libfieldFunctionObjects.so");\n'
        f"        fields          ({' '.join(probe_fields)});\n"
        "        writeControl    timeStep;\n"
        "        writeInterval   1;\n"
        "        probeLocations\n        (\n"
        f"{loc_lines}\n"
        "        );\n    }\n"
    )
    return block, None
