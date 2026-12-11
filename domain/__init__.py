"""Frozen scheme, boundary, explosive, and gauge text.

Generators call these builders. This package imports only the standard
library and existing pure-domain modules.
"""

from domain.boundaries import (
    boundary_block_3d,
    scalar_boundary_1d,
    scalar_boundary_2d,
    vector_boundary_1d,
    vector_boundary_2d,
)
from domain.explosives import BIRCH_MURNAGHAN, jwl_eos_1d, jwl_eos_2d, jwl_eos_3d
from domain.gauges import (
    gauges_block_1d,
    probes_block_1d,
    probes_block_2d,
    probes_block_3d,
    watchdog_block_1d,
)
from domain.schemes import fv_schemes_body, fv_solution_body

__all__ = (
    "BIRCH_MURNAGHAN",
    "boundary_block_3d",
    "fv_schemes_body",
    "fv_solution_body",
    "gauges_block_1d",
    "jwl_eos_1d",
    "jwl_eos_2d",
    "jwl_eos_3d",
    "probes_block_1d",
    "probes_block_2d",
    "probes_block_3d",
    "scalar_boundary_1d",
    "scalar_boundary_2d",
    "vector_boundary_1d",
    "vector_boundary_2d",
    "watchdog_block_1d",
)
