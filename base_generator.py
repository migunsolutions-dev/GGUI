"""Backwards-compatible shim. Implementation lives in generators.base."""
from generators.base import (
    ALPHA_C4_CHECK_SCRIPT,
    ALPHA_C4_CHECK_SCRIPT_1D,
    IG_SOURCE_CHECK_SCRIPT,
    BaseGenerator,
    ig_source_check_script,
)

__all__ = [
    "ALPHA_C4_CHECK_SCRIPT",
    "ALPHA_C4_CHECK_SCRIPT_1D",
    "IG_SOURCE_CHECK_SCRIPT",
    "BaseGenerator",
    "ig_source_check_script",
]
