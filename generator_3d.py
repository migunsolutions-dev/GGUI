"""Backwards-compatible shim. Implementation lives in generators."""
from generators.embedded_scripts_3d import _REMAP_RADIAL_SCRIPT
from generators.generator_3d import (
    Generator3D,
    _is_time_like_dir,
    _split_source_case_and_time,
)
from generators.startup_3d import (
    STARTUP_REFINEMENT_CAP,
    _charge_radius_for_capture,
    _charge_radius_m,
    bounded_startup_buffer,
    build_charge_capture_impossible_message,
    build_inside_insufficient_for_capture_message,
    charge_capture_possible,
    check_coarse_mesh_would_fail,
    compute_startup_refinement_split,
    effective_charge_refine,
)

__all__ = [
    "Generator3D",
    "STARTUP_REFINEMENT_CAP",
    "_REMAP_RADIAL_SCRIPT",
    "_charge_radius_for_capture",
    "_charge_radius_m",
    "_is_time_like_dir",
    "_split_source_case_and_time",
    "bounded_startup_buffer",
    "build_charge_capture_impossible_message",
    "build_inside_insufficient_for_capture_message",
    "charge_capture_possible",
    "check_coarse_mesh_would_fail",
    "compute_startup_refinement_split",
    "effective_charge_refine",
]
