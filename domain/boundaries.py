"""Historical boundaryField text for the 1D wedge, 2D axisymmetric wedge, and 3D box.

Patch types stay on the dimension that wrote them. 3D transmitting faces are
``inletOutlet``. 1D and 2D open pressure faces are ``pressureWaveTransmissive``.
"""

from __future__ import annotations

from typing import Dict, Iterable, Mapping, Optional

from axisymmetric_2d import BOUNDARY_OPEN
from models import BOUNDARY_1D_REFLECT

_PATCHES_1D = ("origin", "outlet", "axis", "outerCone", "wedgeFront", "wedgeBack")
_SYMMETRY_1D = ("axis", "outerCone", "origin")
_BOX_FACES = ("minX", "maxX", "minY", "maxY", "minZ", "maxZ")


def scalar_boundary_1d(field_name: str, right_boundary: str, p_atm) -> str:
    """1D scalar ``boundaryField``. Outlet pressure uses ``p_atm`` unchanged."""
    lines = ["boundaryField", "{"]
    for patch in _PATCHES_1D:
        if patch.startswith("wedge"):
            lines.append(f"    {patch} {{ type wedge; }}")
        elif patch in _SYMMETRY_1D:
            lines.append(f"    {patch} {{ type symmetry; }}")
        elif patch == "outlet":
            if right_boundary != BOUNDARY_1D_REFLECT and field_name == "p":
                lines.append(
                    f"    {patch} {{ type pressureWaveTransmissive; value uniform {p_atm}; }}"
                )
            else:
                lines.append(f"    {patch} {{ type zeroGradient; }}")
        else:
            lines.append(f"    {patch} {{ type zeroGradient; }}")
    lines.append("}\n")
    return "\n".join(lines)


def vector_boundary_1d(right_boundary: str) -> str:
    """1D velocity ``boundaryField``. A reflecting outlet is ``slip``."""
    lines = ["boundaryField", "{"]
    for patch in _PATCHES_1D:
        if patch.startswith("wedge"):
            lines.append(f"    {patch} {{ type wedge; }}")
        elif patch in _SYMMETRY_1D:
            lines.append(f"    {patch} {{ type symmetry; }}")
        elif patch == "outlet" and right_boundary == BOUNDARY_1D_REFLECT:
            lines.append(f"    {patch} {{ type slip; }}")
        else:
            lines.append(f"    {patch} {{ type zeroGradient; }}")
    lines.append("}\n")
    return "\n".join(lines)


def scalar_boundary_2d(
    field_name: str,
    internal: float,
    bottom: str,
    outer: str,
    top: str,
) -> str:
    """2D scalar ``boundaryField``. Open pressure uses ``.12g``."""
    presets = (
        ("ground", bottom),
        ("outerRadius", outer),
        ("top", top),
    )
    lines = ["boundaryField", "{"]
    for patch, preset in presets:
        if preset == BOUNDARY_OPEN and field_name == "p":
            lines.append(
                f"    {patch} {{ type pressureWaveTransmissive; value uniform {internal:.12g}; }}"
            )
        else:
            lines.append(f"    {patch} {{ type zeroGradient; }}")
    lines.extend(
        (
            "    wedge0 { type wedge; }",
            "    wedge1 { type wedge; }",
            "    defaultFaces { type empty; }",
            "}\n",
        )
    )
    return "\n".join(lines)


def vector_boundary_2d(bottom: str, outer: str, top: str) -> str:
    """2D velocity ``boundaryField``. Open is ``zeroGradient``; otherwise ``slip``."""
    presets = (
        ("ground", bottom),
        ("outerRadius", outer),
        ("top", top),
    )
    lines = ["boundaryField", "{"]
    for patch, preset in presets:
        bc = "slip" if preset != BOUNDARY_OPEN else "zeroGradient"
        lines.append(f"    {patch} {{ type {bc}; }}")
    lines.extend(
        (
            "    wedge0 { type wedge; }",
            "    wedge1 { type wedge; }",
            "    defaultFaces { type empty; }",
            "}\n",
        )
    )
    return "\n".join(lines)


def boundary_block_3d(
    val_str: str,
    *,
    is_vector: bool = False,
    boundaries: Optional[Mapping[str, str]] = None,
    obstacle_patch_names: Optional[Iterable[str]] = None,
) -> str:
    """3D box ``boundaryField``.

    Face order is minX, maxX, minY, maxY, minZ, maxZ, then any extra keys in
    ``boundaries``, then obstacle patches. Reflecting is ``slip`` on velocity
    and ``zeroGradient`` on scalars. Every other type, including Transmitting,
    is ``inletOutlet``.
    """
    lines = ["boundaryField", "{"]
    default_bounds: Dict[str, str] = {name: "Transmitting" for name in _BOX_FACES}
    user_bounds = {**default_bounds, **dict(boundaries or {})}
    for face_name, b_type in user_bounds.items():
        lines.append(f"    {face_name}")
        lines.append("    {")
        if b_type == "Reflecting":
            lines.append(
                "        type            slip;"
                if is_vector
                else "        type            zeroGradient;"
            )
        else:
            lines.append("        type            inletOutlet;")
            lines.append(f"        inletValue      uniform {val_str};")
            lines.append(f"        value           uniform {val_str};")
        lines.append("    }")
    for patch_name in obstacle_patch_names or ():
        lines.append(f"    {patch_name}")
        lines.append("    {")
        lines.append(
            "        type            slip;"
            if is_vector
            else "        type            zeroGradient;"
        )
        lines.append("    }")
    lines.append("}")
    return "\n".join(lines)
