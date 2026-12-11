"""3D startup refinement policy and setFields/topoSet/refineMesh writers."""

import os
import math
from typing import Dict, Any, Optional, Tuple
from charge_capture import resolve_charge_capture_radius_m, CAPTURE_CELL_SAFETY
from initialization_plan import build_initialization_plan
from models import CaseInputs3D
from generators.embedded_scripts_3d import CHECK_CHARGE_REGION_SCRIPT

def effective_charge_refine(inputs) -> int:
    """Compute the effective charge refinement level.

    If the user-specified level (``charge_refinement_level``) is 0 but the
    charge sphere/cylinder is smaller than the base cell, we auto-raise the
    refinement level so that ``setRefinedFields`` will refine the mesh enough
    to contain at least one cell inside the charge volume.

    Returns the effective level (may be larger than the user value).
    """
    user_level = getattr(inputs, "charge_refinement_level", 0)
    shape = getattr(inputs, "charge_shape", "")
    if shape not in ("Sphere", "Hemisphere", "Cylinder"):
        return user_level  # Cuboid uses boxToCell – mesh resolution less critical

    cell_size = getattr(inputs, "cell_size", 0.5)
    mass_kg = getattr(inputs, "mass_kg", 1.0)
    rho = getattr(inputs, "rho_charge", 0) or 1600.0
    if rho <= 0:
        rho = 1600.0
    vol = mass_kg / rho

    if shape == "Sphere":
        charge_radius = ((3.0 * vol) / (4.0 * math.pi)) ** (1.0 / 3.0)
    elif shape == "Hemisphere":
        charge_radius = ((3.0 * vol) / (2.0 * math.pi)) ** (1.0 / 3.0)
    else:  # Cylinder
        charge_radius = getattr(inputs, "cylinder_radius", 0) or 0.05
        if charge_radius <= 0:
            charge_radius = 0.05

    # Need cell_size / 2^level < 2 * charge_radius (diameter) so that at
    # least one cell centre falls inside the charge.  Solve for level:
    #   level > log2(cell_size / (2 * charge_radius))
    if charge_radius > 0 and cell_size > 2 * charge_radius:
        min_level = math.ceil(math.log2(cell_size / (2 * charge_radius)))
        return max(user_level, min_level)

    # Charge is large enough for the mesh → user's own value is fine,
    # but guarantee at least 1 when user asked for refinement.
    return user_level


def _charge_radius_m(inputs) -> float:
    shape = getattr(inputs, "charge_shape", "")
    mass_kg = float(getattr(inputs, "mass_kg", 0.0) or 0.0)
    rho = float(getattr(inputs, "rho_charge", 0.0) or 0.0) or 1600.0
    if rho <= 0.0:
        rho = 1600.0
    volume = mass_kg / rho if rho else 0.0
    if shape == "Sphere" and volume > 0.0:
        return ((3.0 * volume) / (4.0 * math.pi)) ** (1.0 / 3.0)
    if shape == "Hemisphere" and volume > 0.0:
        return ((3.0 * volume) / (2.0 * math.pi)) ** (1.0 / 3.0)
    if shape == "Cylinder":
        radius = float(getattr(inputs, "cylinder_radius", 0.0) or 0.0)
        if radius <= 0.0:
            radius = float(getattr(inputs, "charge_capture_radius", 0.0) or 0.0)
        return radius
    return 0.0


def bounded_startup_buffer(inputs, requested: int) -> int:
    """Keep startup refinement off a boundary the charge does not already touch.

    ``setRefinedFields`` grows the charge by this many base cells and then
    refines that whole region. On the 16-cell acceptance domain a buffer of 5
    reached every boundary. The first 3D unrefine of that region collapsed a
    face and blastFoam aborted in ``fvPatch::nf``. A buffer that leaves one
    base cell of the original mesh outside the refined region     unrefines and
    runs. A gap of one base cell or less means the charge already lies on that
    boundary, as a hemisphere or the building tutorial charge does, and that
    side is not used to reduce the buffer.
    """
    requested = max(0, int(requested))
    cell = float(getattr(inputs, "cell_size", 0.0) or 0.0)
    if requested == 0 or cell <= 0.0:
        return requested
    radius = _charge_radius_m(inputs)
    if radius <= 0.0:
        return requested
    centre = getattr(inputs, "charge_center", None)
    low = getattr(inputs, "min_point", None)
    high = getattr(inputs, "max_point", None)
    if not centre or not low or not high:
        return requested
    gaps = []
    for axis in range(3):
        for gap in (
            (float(centre[axis]) - float(low[axis]) - radius) / cell,
            (float(high[axis]) - float(centre[axis]) - radius) / cell,
        ):
            # A gap of one base cell or less means the charge already lies against
            # that boundary. A hemisphere on the ground, and the building tutorial
            # charge, are in that position and keep the requested buffer.
            if gap > 1.0:
                gaps.append(gap)
    if not gaps:
        return requested
    allowed = max(0, int(math.floor(min(gaps))) - 1)
    return min(requested, allowed)


def check_coarse_mesh_would_fail(inputs) -> Optional[str]:
    """Fail-fast: if no startup charge refinement and base mesh is too coarse to capture
    the charge by center-based selection, return an error message; else return None.
    Used to avoid running init that would fail with 'No cells captured inside the charge volume'.
    """
    enable_dyn = getattr(inputs, "enable_dyn_refine", None)
    charge_level = max(0, getattr(inputs, "charge_refinement_level", 0) or 0)
    startup_refine = enable_dyn and charge_level > 0
    if startup_refine:
        return None
    shape = getattr(inputs, "charge_shape", "")
    if shape not in ("Sphere", "Hemisphere", "Cylinder"):
        return None
    cell_size = max(1e-9, getattr(inputs, "cell_size", 0.5))
    mass_kg = getattr(inputs, "mass_kg", 1.0)
    rho = getattr(inputs, "rho_charge", 0) or 1600.0
    if shape == "Sphere":
        vol = mass_kg / max(1e-9, rho)
        charge_radius = ((3.0 * vol) / (4.0 * math.pi)) ** (1.0 / 3.0)
    elif shape == "Hemisphere":
        vol = mass_kg / max(1e-9, rho)
        charge_radius = ((3.0 * vol) / (2.0 * math.pi)) ** (1.0 / 3.0)
    else:
        charge_radius = getattr(inputs, "cylinder_radius", 0) or 0.05
    if charge_radius <= 0:
        return None
    # For at least one cell center to lie inside a sphere of radius charge_radius,
    # we need cell_size < 2*charge_radius/sqrt(3) (nearest cell center at distance ~ 0.5*cell_size*sqrt(3))
    if cell_size >= (2.0 * charge_radius / math.sqrt(3.0)):
        return (
            "Base mesh is too coarse to capture the charge: no cell centers fall inside the charge region. "
            "Either reduce Cell Size, or enable Dyn Mesh (AMR) and set Charge pre-refinement (Inside) > 0 "
            "so that startup mesh refinement runs before charge fill."
        )
    return None


# Maximum startup refineMesh levels (avoids runaway refinement).
STARTUP_REFINEMENT_CAP = 6

def build_charge_capture_impossible_message(
    inputs, dims: Dict[str, float],
) -> tuple:
    """Build user-facing no-capture message and suggested max cell size.
    Returns (message: str, suggested_cell_size_max: Optional[float]).
    Use when charge_capture_possible is False. Message explains what failed, why, and what to change
    (reduce Cell Size or enlarge charge). Does not suggest increasing Inside (capture must be possible on base mesh first)."""
    shape = getattr(inputs, "charge_shape", "")
    cell_size = max(1e-9, getattr(inputs, "cell_size", 0.5))
    explain = (
        "The base mesh is too coarse relative to the charge size: no base-mesh cell centres lie inside the charge. "
        "Charge-interior refinement (Inside) cannot start because the charge region cannot be selected. "
        "At least one base-mesh cell centre must lie inside the charge before charge-interior refinement can run."
    )
    action = (
        "Reduce base Cell Size below the suggested value so that at least one cell centre lies inside the charge, "
        "or enlarge the charge if the geometry was entered incorrectly. "
        "Do not rely on increasing Inside alone to fix this; capture must be possible on the base mesh first."
    )
    suggested = None

    if shape == "Sphere":
        r = float(dims.get("radius", 0.05))
        if r <= 0:
            return "Charge capture check: charge radius is zero or missing.", None
        # At least one cell centre inside sphere: cell_size < 2*R/sqrt(3)
        h_max = (2.0 * r) / math.sqrt(3.0)
        suggested = h_max
        size_info = "Charge shape: Sphere. Charge radius: %.6g m. Current base Cell Size: %.6g m." % (r, cell_size)
        threshold_info = "Reduce Cell Size below approximately %.6g m." % suggested
        msg = "Charge capture failed.\n\n%s\n\n%s\n\n%s %s\n\n%s" % (explain, action, size_info, threshold_info, action)
        return msg, suggested

    if shape == "Cylinder":
        r = float(dims.get("radius", 0.05))
        length = dims.get("length", 0.1)
        if r <= 0:
            return "Charge capture check: cylinder radius is zero or missing.", None
        h_max = (2.0 * r) / math.sqrt(3.0)
        suggested = h_max
        size_info = (
            "Charge shape: Cylinder. Radius: %.6g m, length: %.6g m. Current base Cell Size: %.6g m."
            % (r, length, cell_size)
        )
        threshold_info = "Reduce Cell Size below approximately %.6g m (based on cylinder radius)." % suggested
        msg = "Charge capture failed.\n\n%s\n\n%s\n\n%s %s\n\n%s" % (explain, action, size_info, threshold_info, action)
        return msg, suggested

    if shape == "Cuboid":
        L = dims.get("length", 0.1)
        W = dims.get("width", 0.1)
        H = dims.get("height", 0.1)
        if L <= 0 or W <= 0 or H <= 0:
            return "Charge capture check: cuboid dimensions are zero or missing.", None
        min_side = min(L, W, H)
        h_max = min_side / math.sqrt(3.0)
        suggested = h_max
        size_info = (
            "Charge shape: Cuboid. Dimensions (L x W x H): %.6g x %.6g x %.6g m. Current base Cell Size: %.6g m."
            % (L, W, H, cell_size)
        )
        threshold_info = "Reduce Cell Size below approximately %.6g m (based on smallest side)." % suggested
        msg = "Charge capture failed.\n\n%s\n\n%s\n\n%s %s\n\n%s" % (explain, action, size_info, threshold_info, action)
        return msg, suggested

    size_info = "Current base Cell Size: %.6g m." % cell_size
    msg = "Charge capture failed.\n\n%s\n\n%s\n\n%s" % (explain, action, size_info)
    return msg, None


def charge_capture_possible(inputs, dims: Dict[str, float]) -> tuple:
    """Return (possible: bool, message: Optional[str]). If not possible, message is the rich user-facing reason (no auto-adjustment)."""
    shape = getattr(inputs, "charge_shape", "")
    cell_size = max(1e-9, getattr(inputs, "cell_size", 0.5))
    if shape == "Sphere":
        r = float(dims.get("radius", 0.05))
        if r <= 0:
            return True, None
        h_max = (2.0 * r) / math.sqrt(3.0)
        if cell_size >= h_max:
            msg, _ = build_charge_capture_impossible_message(inputs, dims)
            return False, msg
        return True, None
    if shape == "Cylinder":
        r = float(dims.get("radius", 0.05))
        if r <= 0:
            return True, None
        h_max = (2.0 * r) / math.sqrt(3.0)
        if cell_size >= h_max:
            msg, _ = build_charge_capture_impossible_message(inputs, dims)
            return False, msg
        return True, None
    if shape == "Cuboid":
        L = dims.get("length", 0.1)
        W = dims.get("width", 0.1)
        H = dims.get("height", 0.1)
        if L <= 0 or W <= 0 or H <= 0:
            return True, None
        min_side = min(L, W, H)
        if cell_size >= min_side / math.sqrt(3.0):
            msg, _ = build_charge_capture_impossible_message(inputs, dims)
            return False, msg
        return True, None
    return True, None


def build_inside_insufficient_for_capture_message(
    inside_level: int,
    n_capture_needed: int,
    inputs,
    dims: Dict[str, float],
) -> str:
    """Build user-facing message when Inside < n_capture_needed.

    The criterion is that the user-requested inside_level must be enough to progressively
    refine the mesh until the true charge geometry can be seeded.  This is entirely
    controlled by the user's Inside setting and base Cell Size — no automatic correction
    or geometry inflation is applied.
    """
    cell_size = max(1e-9, getattr(inputs, "cell_size", 0.5))
    shape = getattr(inputs, "charge_shape", "")
    intro = (
        "The current inner refinement settings are insufficient to create a valid refined "
        "inner initialization region for this charge geometry and base mesh.\n\n"
        "Requested Inside level   : %d\n"
        "Minimum Inside required  : %d\n"
        "Base Cell Size           : %.6g m\n\n"
    ) % (inside_level, n_capture_needed, cell_size)
    if shape == "Sphere":
        r = float(dims.get("radius", 0.05))
        intro += "Charge: Sphere, radius %.6g m.\n\n" % r
    elif shape == "Cylinder":
        r = float(dims.get("radius", 0.05))
        length = dims.get("length", 0.1)
        intro += "Charge: Cylinder, radius %.6g m, length %.6g m.\n\n" % (r, length)
    elif shape == "Cuboid":
        L, W, H = dims.get("length", 0.1), dims.get("width", 0.1), dims.get("height", 0.1)
        intro += "Charge: Cuboid %.6g × %.6g × %.6g m.\n\n" % (L, W, H)
    else:
        intro += "Charge shape: %s.\n\n" % (shape or "unknown")
    guidance = (
        "Increase Charge pre-refinement (Inside) to at least %d, or reduce the base Cell Size. "
        "No automatic corrective mesh inflation or hidden capture refinement will be applied."
    ) % n_capture_needed
    return intro + guidance


def _charge_radius_for_capture(inputs, dims: Dict[str, float]) -> float:
    """Effective charge radius [m] used for startup capture criterion (cell center inside region).
    Sphere: geometric radius. Cylinder: radius (radial extent). Cuboid: not used for startup split."""
    shape = getattr(inputs, "charge_shape", "")
    if shape in ("Sphere", "Hemisphere"):
        return float(dims.get("radius", 0.05))
    if shape == "Cylinder":
        return float(dims.get("radius", 0.05))
    return 0.0


def compute_startup_refinement_split(
    inputs, dims: Dict[str, float],
) -> Dict[str, Any]:
    """Compute how to split the user's target Inside level into startup (refineMesh) vs remaining (setRefinedFields).

    The user's "Charge pre-refinement (Inside)" is the TARGET FINAL refinement level relative to base cell size.
    We split into:
      - startup_levels: topoSet + refineMesh runs before charge fill (for capture).
      - remaining_inside_levels: level used in setRefinedFields (refineInternal) so total = target.

    Formula for startup_levels_needed (mesh-first capture):
      - For at least one cell center to lie inside a sphere of radius R, we need
        cell size after startup h_after < 2*R/sqrt(3) (worst case: origin at cell corner).
      - h_after = h_base / 2^n  =>  n >= ceil(log2(h_base / (2*R/sqrt(3)))).
    Capped at STARTUP_REFINEMENT_CAP. No backup regions.

    Returns dict with:
      startup_levels_needed, startup_levels, remaining_inside_levels,
      target_inside_level, charge_radius_used, h_base, h_final_expected,
      auto_adjusted (bool), message (str, optional warning).
    """
    target_inside_level = max(0, getattr(inputs, "charge_refinement_level", 0) or 0)
    h_base = max(1e-9, getattr(inputs, "cell_size", 0.5))
    charge_radius = _charge_radius_for_capture(inputs, dims)
    shape = getattr(inputs, "charge_shape", "")

    out = {
        "startup_levels_needed": 0,
        "startup_levels": 0,
        "remaining_inside_levels": target_inside_level,
        "target_inside_level": target_inside_level,
        "charge_radius_used": charge_radius,
        "h_base": h_base,
        "h_final_expected": h_base / (2.0 ** target_inside_level) if target_inside_level > 0 else h_base,
        "auto_adjusted": False,
        "message": None,
        "startup_refinement_capped": False,
    }

    if shape not in ("Sphere", "Hemisphere", "Cylinder") or target_inside_level <= 0 or charge_radius <= 0:
        out["remaining_inside_levels"] = target_inside_level
        return out

    # Conservative: need h_after <= 2*R/sqrt(3) so at least one cell center inside sphere of radius R
    # n >= log2(h_base / (2*R/sqrt(3)))  =>  startup_levels_needed = ceil(log2(h_base * sqrt(3) / (2*R)))
    h_max_for_capture = (2.0 * charge_radius) / math.sqrt(3.0)
    if h_base <= h_max_for_capture:
        startup_levels_needed = 0
    else:
        startup_levels_needed = math.ceil(math.log2(h_base / h_max_for_capture))
    startup_levels_needed = max(0, min(startup_levels_needed, STARTUP_REFINEMENT_CAP))
    if startup_levels_needed == STARTUP_REFINEMENT_CAP and h_base / (2.0 ** STARTUP_REFINEMENT_CAP) > h_max_for_capture:
        out["startup_refinement_capped"] = True

    out["startup_levels_needed"] = startup_levels_needed

    # Split: startup_levels = min(needed, target); remaining = target - startup_levels
    # If capture needs more than target, use needed for startup and 0 for remaining (with warning)
    if startup_levels_needed <= target_inside_level:
        startup_levels = startup_levels_needed
        remaining_inside_levels = target_inside_level - startup_levels
    else:
        startup_levels = startup_levels_needed
        remaining_inside_levels = 0
        out["auto_adjusted"] = True
        out["message"] = (
            "Requested Inside level (%d) was too low to capture the charge on the current base mesh. "
            "Startup refinement was increased automatically (%d levels) to ensure capture. "
            "To get the requested finer structure consistently, reduce Cell Size or increase Charge pre-refinement (Inside)."
            % (target_inside_level, startup_levels)
        )

    out["startup_levels"] = startup_levels
    out["remaining_inside_levels"] = remaining_inside_levels
    out["h_final_expected"] = h_base / (2.0 ** (startup_levels + remaining_inside_levels)) if (startup_levels + remaining_inside_levels) > 0 else h_base
    return out


class Startup3DMixin:
    def _build_set_fields_dict_3d(
        self, inputs: CaseInputs3D, dims: Dict[str, float],
        override_charge_refinement_level: Optional[int] = None,
        remaining_inside_levels: Optional[int] = None,
        target_inside_level: Optional[int] = None,
        charge_refinement_by_topo_set: bool = False,
    ) -> str:
        """Build setFieldsDict content for 3D non-remap.

        Refinement inside the charge is handled natively by ``setRefinedFields`` via
        ``refineInternal yes; level N;`` in the region.  This adaptively subdivides
        the mesh until level ``N`` is reached inside the charge region and then sets
        the field — works regardless of base-mesh coarseness (matches the BlastFoam
        ``building3D`` reference tutorial).

        ``override_charge_refinement_level`` replaces the user level when set (e.g. one-off dict rewrite).
        ``charge_refinement_by_topo_set`` is kept for backward compatibility but
        ignored: the native path is always used now.
        """
        _ = charge_refinement_by_topo_set  # accepted for compatibility, not used
        self._last_charge_capture_meta = None
        remap_enabled = getattr(inputs, "remap_enabled", False)
        n_buf = getattr(inputs, "buffer_layers", 2)
        if remap_enabled:
            return self._foam_header("setFieldsDict", "dictionary", "system") + f"""
fields (alpha.c4);
nBufferLayers {n_buf};

defaultFieldValues ( volScalarFieldValue alpha.c4 0 );
regions ( );
"""
        cx, cy, cz = inputs.charge_center
        if override_charge_refinement_level is not None:
            charge_refine = max(0, min(8, override_charge_refinement_level))
        elif target_inside_level is not None:
            charge_refine = max(0, min(8, target_inside_level))
        elif remaining_inside_levels is not None:
            charge_refine = max(0, min(8, remaining_inside_levels))
        else:
            # Authoritative seed: Auto/Manual/Off via initialization / charge_seed_plan.
            charge_refine = max(0, min(8, int(build_initialization_plan(inputs).seed_effective)))
        self._last_charge_refinement_dict_level = int(charge_refine)
        apply_refine_in_region = charge_refine > 0
        use_refined = charge_refine > 0 and inputs.charge_shape in ("Sphere", "Hemisphere", "Cylinder")
        rho = inputs.rho_charge if inputs.rho_charge > 0 else 1600.0
        mass = inputs.mass_kg  # Always user mass; never inflate

        if override_charge_refinement_level is None:
            if inputs.charge_shape in ("Sphere", "Hemisphere", "Cylinder"):
                charge_radius = dims.get("radius", 0.1)
                half_l = None
                if inputs.charge_shape == "Cylinder":
                    if getattr(inputs, "charge_length", None) and inputs.charge_length > 1e-9:
                        half_l = inputs.charge_length / 2.0
                    elif getattr(inputs, "charge_aspect", None) and inputs.charge_aspect > 1e-9:
                        half_l = charge_radius * inputs.charge_aspect
                    else:
                        half_l = charge_radius * 2.5
                self._validate_charge_position(inputs, charge_radius, half_extent_axis=half_l)
            elif inputs.charge_shape == "Cuboid":
                if "length" in dims and "width" in dims and "height" in dims:
                    L, W, H = dims["length"], dims["width"], dims["height"]
                    half_max = max(L, W, H) / 2.0
                    self._validate_charge_position(inputs, half_max, half_extent_axis=half_max)
                else:
                    side = dims.get("side", 0.1)
                    self._validate_charge_position(inputs, side / 2.0, half_extent_axis=side / 2.0)

        # Charge capture region (setFieldsDict keyword ``backup``): minimal search volume so
        # setRefinedFields can seed mass on a coarse base mesh. Independent of snappy outer
        # transition (outside_extent / bubble_radius_factor auto) — see _resolve_transition_outside_extent_m.
        if inputs.charge_shape == "Hemisphere":
            from physical_charge_geometry import hemisphere_ground_face

            r = dims["radius"]
            _face, normal = hemisphere_ground_face(inputs)
            normal_text = " ".join(f"{component:.12g}" for component in normal)
            ref_part = (
                f"        refineInternal yes;\n        level {charge_refine};\n"
                if apply_refine_in_region
                else ""
            )
            backup_radius, cap_report = resolve_charge_capture_radius_m(inputs, r)
            self._last_charge_capture_meta = cap_report.as_json_dict()
            for warning in cap_report.warnings:
                self._charge_warnings.append(warning)
            region_str = (
                "hemisphericalMassToCell\n    {\n"
                f"        rho {rho:.6g};\n        mass {mass:.6g};\n"
                f"        centre ({cx} {cy} {cz});\n"
                f"        normal ({normal_text});\n"
                "        backup\n        {\n"
                f"            centre ({cx} {cy} {cz});\n"
                f"            radius {backup_radius:.6g};\n"
                f"            normal ({normal_text});\n"
                "        }\n"
                f"{ref_part}        fieldValues ( volScalarFieldValue alpha.c4 1 );\n    }}"
            )
        elif use_refined and inputs.charge_shape == "Sphere":
            r = dims["radius"]
            ref_part = f"        refineInternal yes;\n        level {charge_refine};\n        " if apply_refine_in_region else ""
            backup_radius, cap_report = resolve_charge_capture_radius_m(inputs, r)
            self._last_charge_capture_meta = cap_report.as_json_dict()
            for w in cap_report.warnings:
                self._charge_warnings.append(w)
            backup_block = (
                f"        backup\n        {{\n"
                f"            centre ({cx} {cy} {cz});\n"
                f"            radius {backup_radius:.6g};\n"
                f"        }}\n"
            )
            region_str = (
                f"sphericalMassToCell\n    {{\n        rho {rho:.6g};\n        mass {mass:.6g};\n        centre ({cx} {cy} {cz});\n"
                f"{backup_block}"
                f"{ref_part}fieldValues ( volScalarFieldValue alpha.c4 1 );\n    }}"
            )
        elif use_refined and inputs.charge_shape == "Cylinder":
            r = dims["radius"]
            if hasattr(inputs, "charge_length") and inputs.charge_length > 1e-9:
                length = inputs.charge_length
            elif hasattr(inputs, "charge_aspect") and inputs.charge_aspect > 1e-9:
                length = 2.0 * r * inputs.charge_aspect
            else:
                length = 2.0 * r * 2.5
            half_l = length / 2.0
            if hasattr(inputs, "charge_aspect") and inputs.charge_aspect > 1e-9:
                lbyd = float(inputs.charge_aspect)
            else:
                lbyd = (2.0 * half_l) / (2.0 * r) if r > 1e-9 else 2.5
            dir_map = {"X": "(1 0 0)", "Y": "(0 1 0)", "Z": "(0 0 1)"}
            direction = dir_map.get(inputs.cylinder_axis, "(0 0 1)")
            ref_part = f"        refineInternal yes;\n        level {charge_refine};\n        " if apply_refine_in_region else ""
            # Backup cylinder: same axis, larger radius and robust axial reach.
            # Policy:
            #   backup length = max(charge length, charge diameter)
            # This keeps capture robust for short cylinders and follows the agreed
            # automatic logic without exposing extra UI inputs.
            # If a loaded case provided an explicit backup L, preserve it via
            # charge_backup_length_override.
            axis_idx = {"X": 0, "Y": 1, "Z": 2}.get(getattr(inputs, "cylinder_axis", "Z"), 2)
            l_vec = [0.0, 0.0, 0.0]
            # Axial floor: the backup half-length must strictly exceed the worst-case
            # nearest cell-centre axial distance (0.5*cell_size); otherwise a short charge
            # on a coarse mesh fails capture even when the radial backup is adequate.
            cell_h = max(1e-9, float(getattr(inputs, "cell_size", 0.1)))
            axial_floor = CAPTURE_CELL_SAFETY * cell_h
            loaded_backup_len = getattr(inputs, "charge_backup_length_override", None)
            if loaded_backup_len is not None:
                try:
                    backup_len = float(loaded_backup_len)
                except (TypeError, ValueError):
                    backup_len = max(length, 2.0 * r, axial_floor)
            else:
                backup_len = max(length, 2.0 * r, axial_floor)
            l_vec[axis_idx] = backup_len
            backup_radius, cap_report = resolve_charge_capture_radius_m(inputs, r)
            self._last_charge_capture_meta = cap_report.as_json_dict()
            for w in cap_report.warnings:
                self._charge_warnings.append(w)
            backup_block = (
                f"        backup\n        {{\n"
                f"            centre ({cx} {cy} {cz});\n"
                f"            L ({l_vec[0]:.6g} {l_vec[1]:.6g} {l_vec[2]:.6g});\n"
                f"            radius {backup_radius:.6g};\n"
                f"        }}\n"
            )
            region_str = (
                f"cylindericalMassToCell\n    {{\n        rho {rho:.6g};\n        mass {mass:.6g};\n        centre ({cx} {cy} {cz});\n"
                f"        direction {direction};\n        LbyD {lbyd};\n"
                f"{backup_block}"
                f"{ref_part}fieldValues ( volScalarFieldValue alpha.c4 1 );\n    }}"
            )
        elif inputs.charge_shape == "Sphere":
            r = dims["radius"]
            if apply_refine_in_region:
                region_str = (
                    f"sphereToCell {{ centre ({cx} {cy} {cz}); radius {r:.6g}; "
                    f"refineInternal yes; level {charge_refine}; fieldValues ( volScalarFieldValue alpha.c4 1 ); }}"
                )
            else:
                region_str = f"sphereToCell {{ centre ({cx} {cy} {cz}); radius {r:.6g}; fieldValues ( volScalarFieldValue alpha.c4 1 ); }}"
        elif inputs.charge_shape == "Cuboid":
            if "length" in dims and "width" in dims and "height" in dims:
                half_x, half_y, half_z = dims["length"] / 2.0, dims["width"] / 2.0, dims["height"] / 2.0
            else:
                half_x = half_y = half_z = dims.get("side", 0.1) / 2.0
            x1, x2 = cx - half_x, cx + half_x
            y1, y2 = cy - half_y, cy + half_y
            z1, z2 = cz - half_z, cz + half_z
            if apply_refine_in_region:
                # Backup box: enlarge each half-extent so it strictly encloses the nearest
                # base-cell centre (worst case 0.5*cell on each axis), guaranteeing
                # refineInternal can bootstrap for charges smaller than a base cell.
                # The captured field still uses the physical box, so mass is unchanged.
                cell_h = max(1e-9, float(getattr(inputs, "cell_size", 0.1)))
                bhx = max(half_x, CAPTURE_CELL_SAFETY * 0.5 * cell_h)
                bhy = max(half_y, CAPTURE_CELL_SAFETY * 0.5 * cell_h)
                bhz = max(half_z, CAPTURE_CELL_SAFETY * 0.5 * cell_h)
                backup_box = (
                    f"backup {{ box ({cx - bhx:.6g} {cy - bhy:.6g} {cz - bhz:.6g}) "
                    f"({cx + bhx:.6g} {cy + bhy:.6g} {cz + bhz:.6g}); }} "
                )
                region_str = (
                    f"boxToCell {{ box ({x1:.6g} {y1:.6g} {z1:.6g}) ({x2:.6g} {y2:.6g} {z2:.6g}); "
                    f"{backup_box}refineInternal yes; level {charge_refine}; fieldValues ( volScalarFieldValue alpha.c4 1 ); }}"
                )
            else:
                region_str = f"boxToCell {{ box ({x1:.6g} {y1:.6g} {z1:.6g}) ({x2:.6g} {y2:.6g} {z2:.6g}); fieldValues ( volScalarFieldValue alpha.c4 1 ); }}"
        else:
            r = dims["radius"]
            length = dims.get("length", 0.1)
            half_l = length / 2.0
            p1 = [cx, cy, cz]
            p2 = [cx, cy, cz]
            idx = {"X": 0, "Y": 1, "Z": 2}.get(getattr(inputs, "cylinder_axis", "Z"), 2)
            p1[idx] -= half_l
            p2[idx] += half_l
            if apply_refine_in_region:
                region_str = (
                    f"cylinderToCell {{ p1 ({p1[0]:.6g} {p1[1]:.6g} {p1[2]:.6g}); p2 ({p2[0]:.6g} {p2[1]:.6g} {p2[2]:.6g}); radius {r:.6g}; "
                    f"refineInternal yes; level {charge_refine}; fieldValues ( volScalarFieldValue alpha.c4 1 ); }}"
                )
            else:
                region_str = f"cylinderToCell {{ p1 ({p1[0]:.6g} {p1[1]:.6g} {p1[2]:.6g}); p2 ({p2[0]:.6g} {p2[1]:.6g} {p2[2]:.6g}); radius {r:.6g}; fieldValues ( volScalarFieldValue alpha.c4 1 ); }}"

        n_buf = int(getattr(inputs, "buffer_layers", 2))
        if apply_refine_in_region:
            n_buf = bounded_startup_buffer(inputs, n_buf)
        self._startup_buffer_written = n_buf
        sf = self._foam_header("setFieldsDict", "dictionary", "system") + f"""
fields (alpha.c4);
nBufferLayers {n_buf};

defaultFieldValues ( volScalarFieldValue alpha.c4 0 );
regions ( {region_str} );
"""
        return sf


    def write_set_fields_dict_only(
        self, case_dir: str, inputs: CaseInputs3D,
        override_charge_refinement_level: Optional[int] = None,
    ) -> None:
        """Write only setFieldsDict (for retry). When override is set, Sphere/Cylinder use MassToCell with that level."""
        dims = self._calculate_charge_dimensions(inputs)
        content = self._build_set_fields_dict_3d(inputs, dims, override_charge_refinement_level)
        self._write_text(os.path.join(case_dir, "system", "setFieldsDict"), content)


    def _write_topo_set_dict_3d(self, case_dir: str, inputs: CaseInputs3D, dims: Dict[str, float]) -> None:
        """Write topoSetDict for optional seed refinement sphere (legacy path). Radius from bubble_radius_factor only — not setRefinedFields capture."""
        cx, cy, cz = inputs.charge_center
        r = dims.get("radius", 0.05)
        factor = max(0.5, min(5.0, getattr(inputs, "bubble_radius_factor", 1.5)))
        rad = r * factor
        content = self._foam_header("topoSetDict", "dictionary", "system") + f"""
actions
(
    {{
        name    chargeBubble;
        type    cellSet;
        action  new;
        source  sphereToCell;
        sourceInfo
        {{
            centre ({cx:.6g} {cy:.6g} {cz:.6g});
            radius {rad:.6g};
        }}
    }}
);
"""
        self._write_text(os.path.join(case_dir, "system", "topoSetDict"), content)


    def _write_refine_mesh_dict_3d(self, case_dir: str) -> None:
        """Write refineMeshDict to refine the chargeBubble cellSet (one level). OF9 format with global coordinateSystem."""
        content = self._foam_header("refineMeshDict", "dictionary", "system") + """
set                 chargeBubble;
coordinateSystem    global;

globalCoeffs
{
    e1              (1 0 0);
    e2              (0 1 0);
    e3              (0 0 1);
}

directions          ( e1 e2 e3 );
useHexTopology      yes;
geometricCut        no;
writeMesh           no;
"""
        self._write_text(os.path.join(case_dir, "system", "refineMeshDict"), content)


    def _write_topo_set_charge_from_field_dict(self, case_dir: str) -> None:
        """Write topoSet_chargeFromFieldDict: cellSet chargeCells = cells where alpha.c4 > 0.5 (for adding remaining levels after setRefinedFields)."""
        content = self._foam_header("topoSet_chargeFromFieldDict", "dictionary", "system") + """
actions
(
    {
        name    chargeCells;
        type    cellSet;
        action  new;
        source  fieldToCell;
        sourceInfo
        {
            field alpha.c4;
            min   0.5;
            max   1.0;
        }
    }
);
"""
        self._write_text(os.path.join(case_dir, "system", "topoSet_chargeFromFieldDict"), content)


    def _write_refine_mesh_charge_dict(self, case_dir: str, set_name: str = "chargeRegion") -> None:
        """Write refineMesh_chargeDict to refine the given cellSet (one level per run). OF9 format with global coordinateSystem."""
        content = self._foam_header("refineMesh_chargeDict", "dictionary", "system") + f"""
set                 {set_name};
coordinateSystem    global;

globalCoeffs
{{
    e1              (1 0 0);
    e2              (0 1 0);
    e3              (0 0 1);
}}

directions          ( e1 e2 e3 );
useHexTopology      yes;
geometricCut        no;
writeMesh           no;
"""
        self._write_text(os.path.join(case_dir, "system", "refineMesh_chargeDict"), content)


    def _cuboid_physical_extents_m(self, dims: Dict[str, float]) -> Tuple[float, float, float]:
        """Return (Lx, Ly, Lz) actually used for cuboid setFields/snappy/transition (matches _build_set_fields_dict_3d)."""
        if "length" in dims and "width" in dims and "height" in dims:
            return (float(dims["length"]), float(dims["width"]), float(dims["height"]))
        side = float(dims.get("side", 0.0))
        return (side, side, side)


    def _cuboid_charge_geometry_meta(self, inputs: CaseInputs3D, dims: Dict[str, float]) -> dict:
        """Structured cuboid geometry for case_init_mode.json (same box as OpenFOAM charge regions)."""
        from physical_charge_geometry import physical_charge_geometry

        Lx, Ly, Lz = self._cuboid_physical_extents_m(dims)
        cx, cy, cz = (float(inputs.charge_center[0]), float(inputs.charge_center[1]), float(inputs.charge_center[2]))
        hx, hy, hz = Lx / 2.0, Ly / 2.0, Lz / 2.0
        vol = Lx * Ly * Lz
        r_eq = ((3.0 * vol) / (4.0 * math.pi)) ** (1.0 / 3.0) if vol > 1e-30 else 0.0
        volume_from_mass = float(inputs.mass_kg) / max(float(inputs.rho_charge), 1e-30)
        # dims_dict always includes length/width/height for cubes; use authoritative policy.
        volume_driven_cube = (
            physical_charge_geometry(inputs).authoritative == "mass_rho_cube"
        )
        return {
            "shape": "cuboid",
            "length_x_m": Lx,
            "length_y_m": Ly,
            "length_z_m": Lz,
            "volume_m3": vol,
            "volume_from_mass_m3": volume_from_mass,
            "equivalent_spherical_radius_m": r_eq,
            "center_m": [cx, cy, cz],
            "min_corner_m": [cx - hx, cy - hy, cz - hz],
            "max_corner_m": [cx + hx, cy + hy, cz + hz],
            "volume_driven_cube": volume_driven_cube,
        }


    def _charge_size_info(self, inputs: CaseInputs3D, dims: Dict[str, float]) -> str:
        """Return a short human-readable string describing charge dimensions for error messages."""
        shape = getattr(inputs, "charge_shape", "Sphere")
        if shape == "Sphere":
            r = dims.get("radius", 0.0)
            return f"radius={r:.4g} m"
        if shape == "Cylinder":
            r = dims.get("radius", 0.0)
            L = dims.get("length", 0.0)
            ax = getattr(inputs, "cylinder_axis", "Z")
            return f"radius={r:.4g} m, length={L:.4g} m, axis={ax}"
        if shape == "Cuboid":
            Lv, W, H = self._cuboid_physical_extents_m(dims)
            return f"length={Lv:.4g} m, width={W:.4g} m, height={H:.4g} m"
        return ""


    def _write_check_realization_script(self, case_dir: str, inputs: CaseInputs3D, dims: Dict[str, float]) -> None:
        """Write check_realization.py — post-refinement realization verifier.

        Called from Allrun after all topoSet/refineMesh steps, before setRefinedFields.
        Parses the last refineMesh log for global minimum cell size, reads the final
        topoSet_chargeRegion log for cell count, then verifies that the requested Inside
        level was actually realized in the mesh.  Exits non-zero with a precise
        user-facing message if realization fails.
        """
        cell_size = float(getattr(inputs, "cell_size", 0.5))
        shape = getattr(inputs, "charge_shape", "Sphere")
        size_info = self._charge_size_info(inputs, dims)

        script = f'''\
#!/usr/bin/env python3
"""
Post-refinement realization check.
Verifies that the mesh actually realized the charge pre-refinement level the user
requested (Inside).  Fails fast with a precise message when realization is absent
or insufficient so the Allrun exits before setRefinedFields is reached.
"""
import json, math, os, re, sys

CASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODE_PATH = os.path.join(CASE_DIR, "case_init_mode.json")

# ── parameters ──────────────────────────────────────────────────────────────
BASE_CELL_SIZE  = {cell_size!r}
CHARGE_SHAPE    = {shape!r}
CHARGE_SIZE_INFO = {size_info!r}

if not os.path.isfile(MODE_PATH):
    print("check_realization: case_init_mode.json not found, skipping check.")
    sys.exit(0)

with open(MODE_PATH) as _f:
    mode = json.load(_f)

requested_inside = int(mode.get("inside_levels", 0))
capture_levels   = int(mode.get("capture_levels", 0))
charge_levels    = int(mode.get("charge_levels",  0))
total_levels     = capture_levels + charge_levels

if requested_inside == 0 or total_levels == 0:
    print("check_realization: no charge pre-refinement requested, skipping check.")
    sys.exit(0)

expected_min = BASE_CELL_SIZE / (2.0 ** total_levels)

# ── parse global minLen from last refineMesh log ─────────────────────────────
log_file = "log.refineMesh_charge" if charge_levels > 0 else "log.refineMesh_captureEnvelope"
log_path = os.path.join(CASE_DIR, log_file)
min_len = None
if os.path.isfile(log_path):
    with open(log_path, "r", errors="replace") as _f:
        _lines = _f.readlines()
    for _line in reversed(_lines):
        _m = re.search(r\'minLen\\s*:\\s*([\\d.eE+\\-]+)\', _line)
        if _m:
            try:
                min_len = float(_m.group(1))
                break
            except ValueError:
                pass

realized_level = None
if min_len is not None and min_len > 1e-15:
    realized_level = math.floor(math.log2(BASE_CELL_SIZE / min_len))

# ── count cells inside true charge from final topoSet_chargeRegion log ───────
n_charge_cells = 0
topo_log = os.path.join(CASE_DIR, "log.topoSet_chargeRegion")
if os.path.isfile(topo_log):
    with open(topo_log, "r", errors="replace") as _f:
        _content = _f.read()
    for _line in reversed(_content.splitlines()):
        _m = re.search(r\'chargeRegion\\s+now\\s+size\\s+(\\d+)\', _line)
        if _m:
            n_charge_cells = int(_m.group(1))
            break
        _m = re.search(r\'Set\\s+now\\s+size\\s+(\\d+)\', _line)
        if _m:
            n_charge_cells = int(_m.group(1))
            break

# ── evaluate realization ─────────────────────────────────────────────────────
success = True
failure_reason = None

if n_charge_cells == 0:
    success = False
    failure_reason = (
        "No cells found inside the true charge region (chargeRegion cellSet is empty) "
        "after {{}} capture-envelope refinement level(s) and {{}} charge-region refinement level(s).".format(
            capture_levels, charge_levels)
    )
elif realized_level is not None and realized_level < requested_inside - 1:
    # Tolerance of 1 level: very thin charge slices near obstacle boundaries
    # can leave a single-cell-thick inside layer at level N-1; that is acceptable.
    # Below N-1 is a genuine under-refinement failure.
    success = False
    failure_reason = (
        "Global minimum cell size {{:.6g}} m corresponds to realized level {{}}, "
        "but requested Inside level is {{}} (expected minimum cell size <= {{:.6g}} m). "
        "The mesh was under-refined; a stale cellSet may have been used.".format(
            min_len, realized_level, requested_inside, expected_min)
    )

# ── update metadata ──────────────────────────────────────────────────────────
mode["realized_refinement_level"]      = realized_level
mode["smallest_cell_global"]           = min_len
mode["cells_inside_charge_post_refine"] = n_charge_cells
mode["realization_attempted_levels"]   = total_levels

if success:
    msg = (
        "Realization check PASSED. "
        "Realized level: {{}} (requested {{}}). "
        "Global min cell size: {{}} m. "
        "Cells inside charge: {{}}.".format(
            realized_level if realized_level is not None else "N/A",
            requested_inside,
            round(min_len, 8) if min_len is not None else "N/A",
            n_charge_cells,
        )
    )
    mode["realization_status"]  = "success"
    mode["realization_message"] = msg
    print("check_realization: PASS --", msg)
else:
    msg = (
        "Charge pre-refinement realization FAILED.\\n"
        "  Shape            : {{}}\\n"
        "  Charge dimensions: {{}}\\n"
        "  Base Cell Size   : {{:.6g}} m\\n"
        "  Requested Inside : {{}} levels\\n"
        "  Realized level   : {{}}\\n"
        "  Min cell size    : {{}} m\\n"
        "  Expected min     : {{:.6g}} m  (= {{:.6g}} m / 2^{{}})\\n"
        "  Cells in charge  : {{}}\\n"
        "  Reason           : {{}}\\n"
        "  To fix:\\n"
        "    - Reduce base Cell Size to <= {{:.6g}} m\\n"
        "    - OR review charge geometry / location\\n"
        "    - OR increase Inside to {{}} if the mesh cannot be refined further"
    ).format(
        CHARGE_SHAPE,
        CHARGE_SIZE_INFO,
        BASE_CELL_SIZE,
        requested_inside,
        realized_level if realized_level is not None else "N/A",
        round(min_len, 8) if min_len is not None else "N/A",
        expected_min, BASE_CELL_SIZE, total_levels,
        n_charge_cells,
        failure_reason,
        expected_min * 0.5,
        total_levels + 1,
    )
    mode["realization_status"]  = "fail"
    mode["realization_message"] = msg
    with open(MODE_PATH, "w") as _f:
        json.dump(mode, _f, indent=2)
    print("FATAL:", msg)
    sys.exit(1)

with open(MODE_PATH, "w") as _f:
    json.dump(mode, _f, indent=2)
'''
        self._write_text(os.path.join(case_dir, "check_realization.py"), script)


    def _is_charge_capturable_on_base_mesh(self, inputs: CaseInputs3D, dims: Dict[str, float]) -> bool:
        """Return True if snappy can capture the charge geometry on the BASE mesh.

        Snappy's ``refinementRegions mode inside`` needs at least one cell centre inside the
        geometry on the base mesh.  The criterion: smallest half-dimension > cell_size * sqrt(3)/2.

        Used as a routing decision only — not as a generation abort.  When False, the caller
        falls back to the explicit topoSet/refineMesh inner-initialization path (capture
        envelope + refineMesh loops), which can refine the mesh down to the charge level
        regardless of base-mesh coarseness.
        """
        shape = getattr(inputs, "charge_shape", "Sphere")
        cell_size = max(1e-9, getattr(inputs, "cell_size", 0.5))
        threshold = cell_size * math.sqrt(3.0) / 2.0
        if shape == "Sphere":
            r = float(dims.get("radius", 0.05))
            return r > threshold
        if shape == "Cylinder":
            r = float(dims.get("radius", 0.05))
            return r > threshold
        if shape == "Cuboid":
            L = dims.get("length", dims.get("side", 0.1))
            W = dims.get("width", dims.get("side", 0.1))
            H = dims.get("height", dims.get("side", 0.1))
            return min(L, W, H) > cell_size  # cuboid: each side must exceed one cell
        return True  # Unknown shape: allow


    def _capture_levels_needed(self, inputs: CaseInputs3D, dims: Dict[str, float],
                               pre_refined_levels: int = 0) -> int:
        """Minimum additional refineMesh levels (after any snappy pre-refinement) so at least one
        cell centre lies inside the true charge.

        ``pre_refined_levels`` is the number of levels snappy already applied inside the charge
        (via refinementRegions).  After snappy the effective cell size is
        ``cell_size / 2**pre_refined_levels``.  The returned value is the number of
        *further* topoSet+refineMesh passes required.  Capped at STARTUP_REFINEMENT_CAP.
        Returns 0 when the (possibly pre-refined) mesh already captures the charge.
        """
        shape = getattr(inputs, "charge_shape", "")
        base_cell_size = max(1e-9, getattr(inputs, "cell_size", 0.5))
        # Effective cell size after snappy pre-refinement
        cell_size = base_cell_size / (2.0 ** max(0, pre_refined_levels))
        if shape == "Sphere":
            r = float(dims.get("radius", 0.05))
            if r <= 0:
                return 0
            h_max = (2.0 * r) / math.sqrt(3.0)
            if cell_size <= h_max:
                return 0
            n = math.ceil(math.log2(cell_size / h_max))
            return max(0, min(n, STARTUP_REFINEMENT_CAP))
        if shape == "Cylinder":
            r = float(dims.get("radius", 0.05))
            if r <= 0:
                return 0
            h_max = (2.0 * r) / math.sqrt(3.0)
            if cell_size <= h_max:
                return 0
            n = math.ceil(math.log2(cell_size / h_max))
            return max(0, min(n, STARTUP_REFINEMENT_CAP))
        if shape == "Cuboid":
            # Box-axis: at least one cell centre inside box requires cell_size/2^n <= min(L,W,H).
            L = dims.get("length", 0.1)
            W = dims.get("width", 0.1)
            H = dims.get("height", 0.1)
            if L <= 0 or W <= 0 or H <= 0:
                return 0
            min_side = min(L, W, H)
            if cell_size <= min_side:
                return 0
            n = math.ceil(math.log2(cell_size / min_side))
            return max(0, min(n, STARTUP_REFINEMENT_CAP))
        return 0


    def _capture_envelope_dims(self, inputs: CaseInputs3D, dims: Dict[str, float]) -> Dict[str, float]:
        """Compute automatic capture-envelope dimensions so at least one base-mesh cell centre lies inside.
        Envelope may be larger than the true charge; used only for refinement, not for final explosive fill.
        Returns dict with envelope geometry (radius_envelope, length_envelope, or length/width/height_envelope)."""
        cell_size = max(1e-9, getattr(inputs, "cell_size", 0.5))
        # Minimum size so one cell centre can lie inside: for sphere, R >= cell_size * sqrt(3)/2
        min_radius = (cell_size * math.sqrt(3.0) / 2.0) * 1.01
        min_side = (cell_size * math.sqrt(3.0) / 2.0) * 1.01
        shape = getattr(inputs, "charge_shape", "Sphere")
        out = dict(dims)
        if shape == "Sphere":
            r = float(dims.get("radius", 0.05))
            out["radius_envelope"] = max(r, min_radius)
            return out
        if shape == "Cylinder":
            r = float(dims.get("radius", 0.05))
            out["radius_envelope"] = max(r, min_radius)
            # Also inflate length so at least one base-mesh cell centre falls
            # within the cylinder's axial span (needed when charge length <= cell_size).
            out["length_envelope"] = max(float(dims.get("length", 0.1)), cell_size * 1.01)
            return out
        if shape == "Cuboid":
            # Box-axis: for boxToCell at least one base-mesh cell centre must lie inside the box;
            # require each full dimension >= cell_size (half-dim >= cell_size/2). Safety factor 1.01.
            min_side_cuboid = cell_size * 1.01
            L = dims.get("length", 0.1)
            W = dims.get("width", 0.1)
            H = dims.get("height", 0.1)
            out["length_envelope"] = max(L, min_side_cuboid)
            out["width_envelope"] = max(W, min_side_cuboid)
            out["height_envelope"] = max(H, min_side_cuboid)
            return out
        out["radius_envelope"] = max(float(dims.get("radius", 0.05)), min_radius)
        return out


    def _write_topo_set_capture_envelope_dict(self, case_dir: str, inputs: CaseInputs3D, dims: Dict[str, float]) -> None:
        """Write topoSet_captureEnvelopeDict: cellSet captureEnvelope from automatic envelope geometry.
        Envelope may be larger than true charge; used only for refinement. Final fill uses true geometry in setFieldsDict."""
        env = self._capture_envelope_dims(inputs, dims)
        cx, cy, cz = inputs.charge_center
        shape = getattr(inputs, "charge_shape", "Sphere")
        if shape == "Sphere":
            r = env.get("radius_envelope", dims.get("radius", 0.05))
            actions = f"""
    {{
        name    captureEnvelope;
        type    cellSet;
        action  new;
        source  sphereToCell;
        sourceInfo
        {{
            centre ({cx:.6g} {cy:.6g} {cz:.6g});
            radius {r:.6g};
        }}
    }}
"""
        elif shape == "Cylinder":
            r = env.get("radius_envelope", dims.get("radius", 0.05))
            length = env.get("length_envelope", dims.get("length", 0.1))
            half_l = length / 2.0
            p1 = [cx, cy, cz]
            p2 = [cx, cy, cz]
            idx = {"X": 0, "Y": 1, "Z": 2}.get(getattr(inputs, "cylinder_axis", "Z"), 2)
            p1[idx] -= half_l
            p2[idx] += half_l
            actions = f"""
    {{
        name    captureEnvelope;
        type    cellSet;
        action  new;
        source  cylinderToCell;
        sourceInfo
        {{
            p1 ({p1[0]:.6g} {p1[1]:.6g} {p1[2]:.6g});
            p2 ({p2[0]:.6g} {p2[1]:.6g} {p2[2]:.6g});
            radius {r:.6g};
        }}
    }}
"""
        elif shape == "Cuboid":
            L = env.get("length_envelope", dims.get("length", 0.1))
            W = env.get("width_envelope", dims.get("width", 0.1))
            H = env.get("height_envelope", dims.get("height", 0.1))
            half_x, half_y, half_z = L / 2.0, W / 2.0, H / 2.0
            x1, x2 = cx - half_x, cx + half_x
            y1, y2 = cy - half_y, cy + half_y
            z1, z2 = cz - half_z, cz + half_z
            actions = f"""
    {{
        name    captureEnvelope;
        type    cellSet;
        action  new;
        source  boxToCell;
        sourceInfo
        {{
            box ({x1:.6g} {y1:.6g} {z1:.6g}) ({x2:.6g} {y2:.6g} {z2:.6g});
        }}
    }}
"""
        else:
            r = env.get("radius_envelope", dims.get("radius", 0.05))
            actions = f"""
    {{
        name    captureEnvelope;
        type    cellSet;
        action  new;
        source  sphereToCell;
        sourceInfo
        {{
            centre ({cx:.6g} {cy:.6g} {cz:.6g});
            radius {r:.6g};
        }}
    }}
"""
        content = self._foam_header("topoSet_captureEnvelopeDict", "dictionary", "system") + f"""
actions
(
{actions}
);
"""
        self._write_text(os.path.join(case_dir, "system", "topoSet_captureEnvelopeDict"), content)


    def _write_refine_mesh_capture_envelope_dict(self, case_dir: str) -> None:
        """Write refineMesh_captureEnvelopeDict to refine the captureEnvelope cellSet (one level per run). OF9 format with global coordinateSystem."""
        content = self._foam_header("refineMesh_captureEnvelopeDict", "dictionary", "system") + """
set                 captureEnvelope;
coordinateSystem    global;

globalCoeffs
{
    e1              (1 0 0);
    e2              (0 1 0);
    e3              (0 0 1);
}

directions          ( e1 e2 e3 );
useHexTopology      yes;
geometricCut        no;
writeMesh           no;
"""
        self._write_text(os.path.join(case_dir, "system", "refineMesh_captureEnvelopeDict"), content)


    def _write_topo_set_charge_region_dict(self, case_dir: str, inputs: CaseInputs3D, dims: Dict[str, float]) -> None:
        """Write topoSet_chargeRegionDict: cellSet chargeRegion from charge geometry (sphereToCell/cylinderToCell/boxToCell). Used for Inside-only refinement."""
        cx, cy, cz = inputs.charge_center
        shape = getattr(inputs, "charge_shape", "Sphere")
        if shape == "Sphere":
            r = dims.get("radius", 0.05)
            actions = f"""
    {{
        name    chargeRegion;
        type    cellSet;
        action  new;
        source  sphereToCell;
        sourceInfo
        {{
            centre ({cx:.6g} {cy:.6g} {cz:.6g});
            radius {r:.6g};
        }}
    }}
"""
        elif shape == "Cylinder":
            r = dims.get("radius", 0.05)
            length = dims.get("length", 0.1)
            half_l = length / 2.0
            p1 = [cx, cy, cz]
            p2 = [cx, cy, cz]
            idx = {"X": 0, "Y": 1, "Z": 2}.get(getattr(inputs, "cylinder_axis", "Z"), 2)
            p1[idx] -= half_l
            p2[idx] += half_l
            actions = f"""
    {{
        name    chargeRegion;
        type    cellSet;
        action  new;
        source  cylinderToCell;
        sourceInfo
        {{
            p1 ({p1[0]:.6g} {p1[1]:.6g} {p1[2]:.6g});
            p2 ({p2[0]:.6g} {p2[1]:.6g} {p2[2]:.6g});
            radius {r:.6g};
        }}
    }}
"""
        elif shape == "Cuboid":
            if "length" in dims and "width" in dims and "height" in dims:
                L, W, H = dims["length"], dims["width"], dims["height"]
                half_x, half_y, half_z = L / 2.0, W / 2.0, H / 2.0
            else:
                side = dims.get("side", 0.1)
                half_x = half_y = half_z = side / 2.0
            x1, x2 = cx - half_x, cx + half_x
            y1, y2 = cy - half_y, cy + half_y
            z1, z2 = cz - half_z, cz + half_z
            actions = f"""
    {{
        name    chargeRegion;
        type    cellSet;
        action  new;
        source  boxToCell;
        sourceInfo
        {{
            box ({x1:.6g} {y1:.6g} {z1:.6g}) ({x2:.6g} {y2:.6g} {z2:.6g});
        }}
    }}
"""
        else:
            r = dims.get("radius", 0.05)
            actions = f"""
    {{
        name    chargeRegion;
        type    cellSet;
        action  new;
        source  sphereToCell;
        sourceInfo
        {{
            centre ({cx:.6g} {cy:.6g} {cz:.6g});
            radius {r:.6g};
        }}
    }}
"""
        content = self._foam_header("topoSet_chargeRegionDict", "dictionary", "system") + f"""
actions
(
{actions}
);
"""
        self._write_text(os.path.join(case_dir, "system", "topoSet_chargeRegionDict"), content)


    def _write_topo_set_outside_shell_dict(self, case_dir: str, inputs: CaseInputs3D, dims: Dict[str, float]) -> None:
        """Write topoSet_outsideShellDict: outsideShell = outer region minus true charge (shape-consistent: sphere/sphere, cylinder/cylinder, cuboid/box)."""
        cx, cy, cz = inputs.charge_center
        shape = getattr(inputs, "charge_shape", "Sphere")
        cell_size = max(getattr(inputs, "cell_size", 0.1), 1e-9)
        extent_m, _, _ = self._resolve_transition_outside_extent_m(inputs, dims, cell_size)

        if shape == "Sphere":
            r_inner = float(dims.get("radius", 0.05))
            outer_radius = r_inner + extent_m
            content = self._foam_header("topoSet_outsideShellDict", "dictionary", "system") + f"""
actions
(
    {{
        name    outer;
        type    cellSet;
        action  new;
        source  sphereToCell;
        sourceInfo
        {{
            centre ({cx:.6g} {cy:.6g} {cz:.6g});
            radius {outer_radius:.6g};
        }}
    }}
    {{
        name    inner;
        type    cellSet;
        action  new;
        source  sphereToCell;
        sourceInfo
        {{
            centre ({cx:.6g} {cy:.6g} {cz:.6g});
            radius {r_inner:.6g};
        }}
    }}
    {{
        name    outsideShell;
        type    cellSet;
        action  new;
        source  setToCell;
        sourceInfo
        {{
            set outer;
        }}
    }}
    {{
        name    outsideShell;
        type    cellSet;
        action  subtract;
        source  setToCell;
        sourceInfo
        {{
            set inner;
        }}
    }}
);
"""
        elif shape == "Cylinder":
            r_inner = float(dims.get("radius", 0.05))
            length = float(dims.get("length", 0.1))
            half_l = length / 2.0
            half_l_o = half_l + extent_m
            r_outer = r_inner + extent_m
            p1i = [cx, cy, cz]
            p2i = [cx, cy, cz]
            p1o = [cx, cy, cz]
            p2o = [cx, cy, cz]
            idx = {"X": 0, "Y": 1, "Z": 2}.get(getattr(inputs, "cylinder_axis", "Z"), 2)
            p1i[idx] -= half_l
            p2i[idx] += half_l
            p1o[idx] -= half_l_o
            p2o[idx] += half_l_o
            content = self._foam_header("topoSet_outsideShellDict", "dictionary", "system") + f"""
actions
(
    {{
        name    outer;
        type    cellSet;
        action  new;
        source  cylinderToCell;
        sourceInfo
        {{
            p1 ({p1o[0]:.6g} {p1o[1]:.6g} {p1o[2]:.6g});
            p2 ({p2o[0]:.6g} {p2o[1]:.6g} {p2o[2]:.6g});
            radius {r_outer:.6g};
        }}
    }}
    {{
        name    inner;
        type    cellSet;
        action  new;
        source  cylinderToCell;
        sourceInfo
        {{
            p1 ({p1i[0]:.6g} {p1i[1]:.6g} {p1i[2]:.6g});
            p2 ({p2i[0]:.6g} {p2i[1]:.6g} {p2i[2]:.6g});
            radius {r_inner:.6g};
        }}
    }}
    {{
        name    outsideShell;
        type    cellSet;
        action  new;
        source  setToCell;
        sourceInfo
        {{
            set outer;
        }}
    }}
    {{
        name    outsideShell;
        type    cellSet;
        action  subtract;
        source  setToCell;
        sourceInfo
        {{
            set inner;
        }}
    }}
);
"""
        elif shape == "Cuboid":
            if "length" in dims and "width" in dims and "height" in dims:
                L, W, H = dims["length"], dims["width"], dims["height"]
                half_x, half_y, half_z = L / 2.0, W / 2.0, H / 2.0
            else:
                side = dims.get("side", 0.1)
                half_x = half_y = half_z = side / 2.0
            x1_inner, x2_inner = cx - half_x, cx + half_x
            y1_inner, y2_inner = cy - half_y, cy + half_y
            z1_inner, z2_inner = cz - half_z, cz + half_z
            x1_outer, x2_outer = x1_inner - extent_m, x2_inner + extent_m
            y1_outer, y2_outer = y1_inner - extent_m, y2_inner + extent_m
            z1_outer, z2_outer = z1_inner - extent_m, z2_inner + extent_m
            content = self._foam_header("topoSet_outsideShellDict", "dictionary", "system") + f"""
actions
(
    {{
        name    outer;
        type    cellSet;
        action  new;
        source  boxToCell;
        sourceInfo
        {{
            box ({x1_outer:.6g} {y1_outer:.6g} {z1_outer:.6g}) ({x2_outer:.6g} {y2_outer:.6g} {z2_outer:.6g});
        }}
    }}
    {{
        name    inner;
        type    cellSet;
        action  new;
        source  boxToCell;
        sourceInfo
        {{
            box ({x1_inner:.6g} {y1_inner:.6g} {z1_inner:.6g}) ({x2_inner:.6g} {y2_inner:.6g} {z2_inner:.6g});
        }}
    }}
    {{
        name    outsideShell;
        type    cellSet;
        action  new;
        source  setToCell;
        sourceInfo
        {{
            set outer;
        }}
    }}
    {{
        name    outsideShell;
        type    cellSet;
        action  subtract;
        source  setToCell;
        sourceInfo
        {{
            set inner;
        }}
    }}
);
"""
        else:
            r_inner = float(dims.get("radius", 0.05))
            content = self._foam_header("topoSet_outsideShellDict", "dictionary", "system") + f"""
actions
(
    {{
        name    outer;
        type    cellSet;
        action  new;
        source  sphereToCell;
        sourceInfo
        {{
            centre ({cx:.6g} {cy:.6g} {cz:.6g});
            radius {outer_radius:.6g};
        }}
    }}
    {{
        name    inner;
        type    cellSet;
        action  new;
        source  sphereToCell;
        sourceInfo
        {{
            centre ({cx:.6g} {cy:.6g} {cz:.6g});
            radius {r_inner:.6g};
        }}
    }}
    {{
        name    outsideShell;
        type    cellSet;
        action  new;
        source  setToCell;
        sourceInfo
        {{
            set outer;
        }}
    }}
    {{
        name    outsideShell;
        type    cellSet;
        action  subtract;
        source  setToCell;
        sourceInfo
        {{
            set inner;
        }}
    }}
);
"""
        self._write_text(os.path.join(case_dir, "system", "topoSet_outsideShellDict"), content)


    def _write_refine_mesh_outside_dict(self, case_dir: str) -> None:
        """Write refineMesh_outsideDict to refine the outsideShell cellSet (one level per run). OF9 format with global coordinateSystem."""
        content = self._foam_header("refineMesh_outsideDict", "dictionary", "system") + """
set                 outsideShell;
coordinateSystem    global;

globalCoeffs
{
    e1              (1 0 0);
    e2              (0 1 0);
    e3              (0 0 1);
}

directions          ( e1 e2 e3 );
useHexTopology      yes;
geometricCut        no;
writeMesh           no;
"""
        self._write_text(os.path.join(case_dir, "system", "refineMesh_outsideDict"), content)


    def _write_startup_refinement_log(self, case_dir: str, split: Dict[str, Any]) -> None:
        """Write human-readable startup refinement log for transparency."""
        lines = [
            "Startup refinement split (Charge pre-refinement Inside = target final level)",
            "=" * 60,
            "base cell size [m]          : %s" % split.get("h_base"),
            "charge radius (capture) [m]  : %s" % split.get("charge_radius_used"),
            "target Inside level         : %s" % split.get("target_inside_level"),
            "startup_levels_needed       : %s" % split.get("startup_levels_needed"),
            "startup_levels (used)       : %s" % split.get("startup_levels"),
            "remaining_inside_levels     : %s" % split.get("remaining_inside_levels"),
            "expected final cell size [m] : %s" % split.get("h_final_expected"),
        ]
        if split.get("auto_adjusted"):
            lines.append("")
            lines.append("AUTO-ADJUSTED: " + (split.get("message") or "Startup increased for capture."))
        if split.get("startup_refinement_capped"):
            lines.append("")
            lines.append("WARNING: startup_levels capped at %d; capture may still fail. Reduce Cell Size or increase Inside." % STARTUP_REFINEMENT_CAP)
        self._write_text(os.path.join(case_dir, "startup_refinement.log"), "\n".join(lines))


    def _write_charge_region_files(self, case_dir: str, inputs: CaseInputs3D, dims: Dict[str, float]) -> None:
        """Write case_charge_region.json and check_charge_region.py for region + ignition validation (non-remap only)."""
        import json
        cx, cy, cz = inputs.charge_center
        init_pt = getattr(inputs, "initiation_point", None) or inputs.charge_center
        ign_c = [float(init_pt[0]), float(init_pt[1]), float(init_pt[2])]
        ign_r = getattr(self, "_last_initiation_radius_effective", 0.05)
        prov = getattr(inputs, "provenance", {}) or {}
        ign_mode = getattr(inputs, "ignition_mode", "Center of Charge")
        run_ignition_check = (
            ign_mode == "Manual"
            or any(prov.get(k) in ("LOADED", "USER") for k in ("ignition_radius", "initiation_point", "ignition_mode"))
        )
        region = {
            "shape": inputs.charge_shape,
            "center": [float(cx), float(cy), float(cz)],
            "ignition_center": ign_c,
            "ignition_radius": float(ign_r),
            "run_ignition_check": run_ignition_check,
        }
        if inputs.charge_shape == "Hemisphere":
            from physical_charge_geometry import hemisphere_ground_face

            _face, normal = hemisphere_ground_face(inputs)
            region["radius"] = float(dims.get("radius", 0.05))
            region["normal"] = [float(component) for component in normal]
        elif inputs.charge_shape == "Sphere":
            region["radius"] = float(dims.get("radius", 0.05))
        elif inputs.charge_shape == "Cylinder":
            region["radius"] = float(dims.get("radius", 0.05))
            region["length"] = float(dims.get("length", 0.1))
            region["axis"] = getattr(inputs, "cylinder_axis", "Z")
        elif inputs.charge_shape == "Cuboid":
            if "length" in dims and "width" in dims and "height" in dims:
                L, W, H = dims["length"], dims["width"], dims["height"]
                hx, hy, hz = L / 2.0, W / 2.0, H / 2.0
            else:
                s = dims.get("side", 0.1)
                hx = hy = hz = s / 2.0
            region["box"] = [
                cx - hx, cy - hy, cz - hz,
                cx + hx, cy + hy, cz + hz,
            ]
        path_json = os.path.join(case_dir, "case_charge_region.json")
        self._write_text(path_json, json.dumps(region, indent=2))

        script = CHECK_CHARGE_REGION_SCRIPT
        self._write_text(os.path.join(case_dir, "check_charge_region.py"), script)
