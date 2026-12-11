"""3D case generator. Mixins hold mesh, startup, and case-file writers."""

import os
import shutil
from dataclasses import replace
from typing import Optional
from charge_seed_plan import build_charge_seed_plan
from startup_mesh_metadata import build_startup_mesh_metadata, flatten_warnings_for_charge_warnings
from initialization_plan import build_initialization_plan
from mesh_domain import align_domain_to_cell_size
from models import CaseInputs3D
from path_utils import win_to_wsl_path
from remap_snapshot_1d import resolve_remap_source
from startup_capture_guard import require_safe_capture
from generators.base import BaseGenerator
from generators.embedded_scripts_3d import _REMAP_RADIAL_SCRIPT

from generators.mesh_3d import Mesh3DMixin
from generators.startup_3d import Startup3DMixin
from generators.case_files_3d import CaseFiles3DMixin

def _is_time_like_dir(name: str) -> bool:
    """True if name looks like an OpenFOAM time directory (e.g. 0, 0.001, 1e-4)."""
    if not name or not name.strip():
        return False
    try:
        t = float(name.strip())
        return t >= 0
    except ValueError:
        return False

def _split_source_case_and_time(path: str) -> tuple:
    """
    If path ends with a time-directory segment, return (case_dir, time_dir_name).
    Otherwise return (path, None). Ensures rotateFields gets case root and -sourceTime separately.
    """
    norm = os.path.normpath(path.strip())
    if not norm:
        return "", None
    last = os.path.basename(norm)
    if _is_time_like_dir(last):
        parent = os.path.dirname(norm)
        if parent:
            return parent, last
    return norm, None

class Generator3D(Mesh3DMixin, Startup3DMixin, CaseFiles3DMixin, BaseGenerator):
    def __init__(self, base_path: str, openfoam_bashrc: str = "/opt/openfoam9/etc/bashrc"):
        super().__init__(base_path)
        self.openfoam_bashrc = openfoam_bashrc
        self._charge_clipped_by_domain = False  # Set by validate; used for case_init_mode.json
        self._charge_warnings = []  # List of warning strings for Info panel
        self._last_charge_capture_meta: Optional[dict] = None
        self._last_charge_refinement_dict_level: int = 0
        self._last_domain_alignment: Optional[dict] = None
        self._last_transition_region_meta: Optional[dict] = None
        self._last_amr_written_meta: Optional[dict] = None


    def _validate_inputs_basic(self, inputs: CaseInputs3D) -> None:
        """Domain order and global physical limits (before domain snap to cell size)."""
        min_p = inputs.min_point
        max_p = inputs.max_point
        if min_p[0] >= max_p[0]:
            raise ValueError("Domain: Xmin must be less than Xmax.")
        if min_p[1] >= max_p[1]:
            raise ValueError("Domain: Ymin must be less than Ymax.")
        if min_p[2] >= max_p[2]:
            raise ValueError("Domain: Zmin must be less than Zmax.")
        if inputs.cell_size <= 0:
            raise ValueError("Cell size must be positive.")
        if inputs.mass_kg <= 0:
            raise ValueError("Charge mass must be positive.")
        if inputs.rho_charge <= 0:
            raise ValueError("Charge density must be positive.")


    def _validate_inputs(self, inputs: CaseInputs3D) -> None:
        """Full validation including charge center inside (possibly cell-snapped) domain."""
        self._validate_inputs_basic(inputs)
        min_p = inputs.min_point
        max_p = inputs.max_point
        cx, cy, cz = inputs.charge_center
        if not (min_p[0] <= cx <= max_p[0] and min_p[1] <= cy <= max_p[1] and min_p[2] <= cz <= max_p[2]):
            raise ValueError("Charge center must lie inside the domain bounds.")


    def generate(self, case_name: str, inputs: CaseInputs3D) -> str:
        """Generate 3D OpenFOAM case. Returns case_dir.
        
        """
        self._charge_clipped_by_domain = False
        self._charge_warnings = []
        self._last_domain_alignment = None
        self._last_transition_region_meta = None
        self._last_amr_written_meta = None

        try:
            self._validate_inputs_basic(inputs)
        except ValueError as e:
            raise ValueError(f"Invalid 3D inputs: {e}") from e

        # Central non-mutating guard: blocks unsafe seed-0/no-band capture and
        # unsafe Auto charge seeds (remap bypasses). Covers GUI, SimulationService,
        # and direct Generator3D.generate.
        require_safe_capture(inputs)
        self._assert_outer_roundtrip_supported(inputs)

        try:
            align = align_domain_to_cell_size(inputs.min_point, inputs.max_point, inputs.cell_size)
            inputs = replace(inputs, min_point=align.min_point, max_point=align.max_point)
            self._last_domain_alignment = align.to_case_metadata()
            for msg in align.info_messages:
                self._charge_warnings.append(msg)
            self._validate_inputs(inputs)
        except ValueError as e:
            raise ValueError(f"Invalid 3D inputs: {e}") from e

        try:
            case_dir = self.create_case_dirs(case_name)
            dims = self._calculate_charge_dimensions(inputs)
            obstacle_patch_names = self._get_obstacle_patch_names(inputs)

            remap_enabled = getattr(inputs, "remap_enabled", False)
            init_plan = build_initialization_plan(inputs)
            mapped_source_dir_linux = None
            mapped_source_time = None
            remap_resolved = None
            remap_case_path = getattr(inputs, "remap_case_path", "") or ""
            if remap_enabled and remap_case_path.strip():
                source_case_dir_win, source_time_from_path = _split_source_case_and_time(remap_case_path)
                if source_case_dir_win:
                    mapped_source_dir_linux = win_to_wsl_path(source_case_dir_win)
                    remap_time_mode = getattr(inputs, "remap_time_mode", "latest") or "latest"
                    remap_resolved = resolve_remap_source(source_case_dir_win)
                    if remap_resolved.blocked:
                        raise ValueError(remap_resolved.message)
                    if remap_resolved.ok:
                        mapped_source_time = remap_resolved.time_label
                    elif remap_time_mode != "latest":
                        mapped_source_time = (
                            getattr(inputs, "remap_specific_time", None)
                            or source_time_from_path
                        )
                        if not mapped_source_time:
                            raise ValueError("Specific remap time is empty.")
                    else:
                        raise ValueError(
                            remap_resolved.message or "Remap source is unavailable."
                        )

            has_obstacles = bool(getattr(inputs, "obstacles", None))
            if has_obstacles:
                self._setup_obstacles(case_dir, inputs, dims)
                self._write_change_dictionary(case_dir)
            else:
                self._write_snappy_charge_only(case_dir, inputs, dims)
                self._write_change_dictionary(case_dir)

            self._write_block_mesh_3d(case_dir, inputs)
            self._write_relief_panel(case_dir, inputs)
            self._write_initial_conditions_3d(case_dir, inputs, obstacle_patch_names if has_obstacles else None)
            self._write_constant_files_3d(case_dir, inputs, dims)
            remap_start_time = mapped_source_time if remap_enabled else None
            # Single source of truth for startup charge-region refinement:
            # build_initialization_plan / charge_seed_plan (Auto/Manual/Off).
            use_set_refined = init_plan.uses_set_refined_fields
            self._write_system_files_3d(case_dir, inputs, dims, remap_start_time=remap_start_time, use_set_refined_allrun=use_set_refined, use_seed_bubble=False)

            if remap_enabled and mapped_source_dir_linux and mapped_source_time:
                remap_origin = getattr(inputs, "remap_origin", (0.0, 0.0, 0.0))
                self._write_remap_radial_script(case_dir, mapped_source_dir_linux, mapped_source_time, remap_origin)
                import json
                source_meta = {
                    "remap_source_type": (
                        remap_resolved.source_type if remap_resolved is not None else ""
                    ),
                    "source_physical_time": (
                        remap_resolved.physical_time if remap_resolved is not None else None
                    ),
                    "source_time_label": mapped_source_time,
                }
                self._write_text(
                    os.path.join(case_dir, "ggui_remap_source.json"),
                    json.dumps(source_meta, indent=2, sort_keys=True) + "\n",
                )

            solver_app = "blastFoam"
            if not remap_enabled:
                self._write_charge_region_files(case_dir, inputs, dims)
            self._write_check_internal_patch_sh(case_dir)
            self.write_scripts(
                case_dir,
                self.openfoam_bashrc,
                use_snappy=True,
                cores=inputs.cores,
                init_from_1d=remap_enabled and bool(mapped_source_dir_linux and mapped_source_time),
                mapped_source_dir_linux=mapped_source_dir_linux,
                mapped_source_time=mapped_source_time,
                solver_app=solver_app,
                use_set_refined=use_set_refined,
                use_seed_bubble=False,
                startup_refinement_levels=0,
                remaining_inside_levels=0,
                # Charge-region post-init check (writeCellCentres + check_charge_region.py)
                # is a verification step. In fast_run_mode it is skipped to save ~1-2 s
                # of postProcess + Python work; check_alpha_c4.sh still gates the solver.
                use_charge_region_check=(not remap_enabled) and (not getattr(inputs, "fast_run_mode", True)),
                # Native setRefinedFields path: no manual topoSet/refineMesh
                # capture/charge stages → use_charge_interior_refinement=False
                # ensures Allrun runs ``setRefinedFields`` (not ``-noRefine``).
                use_charge_interior_refinement=False,
                set_refined_no_refine=(
                    init_plan.uses_set_refined_fields
                    and not init_plan.performs_internal_refinement
                ),
                inside_levels=int(init_plan.seed_effective),
                capture_levels=0,
                charge_levels=0,
                outside_levels=0,
                charge_capture_impossible_message=None,
                envelope_empty_message=None,
                charge_region_empty_message=None,
                placement_use_setfields=False,
                fast_run_mode=getattr(inputs, "fast_run_mode", True),
            )

            # 3D non-remap only: export init mode and effective values for GUI Info panel
            if not remap_enabled:
                import json
                mode_path = os.path.join(case_dir, "case_init_mode.json")
                ign_rad = getattr(self, "_last_initiation_radius_effective", 0.05)
                ign_rad_req = getattr(self, "_last_initiation_radius_requested", 0.05)
                obs_refine = inputs.obstacles[0].refinement_level if inputs.obstacles else 0
                seed_plan = build_charge_seed_plan(inputs)
                cr_req = int(seed_plan.level_requested)
                cr_dict = int(getattr(self, "_last_charge_refinement_dict_level", init_plan.seed_effective))
                _ref_role_warn = self._refinement_role_warnings(inputs)
                mode = {
                    "set_cmd": init_plan.command,
                    "set_cmd_actual": None,
                    "initialization_plan": init_plan.to_dict(),
                    "charge_seed_plan": seed_plan.to_dict(),
                    "charge_seed_mode": seed_plan.mode,
                    "fallback_reason": None,
                    "initiation_radius_requested": ign_rad_req,
                    "initiation_radius_effective": ign_rad,
                    "smallest_cell_near_charge": getattr(self, "_last_smallest_cell_near_charge", None),
                    "charge_refinement_requested": cr_req,
                    "charge_refinement_effective": cr_dict if use_set_refined else 0,
                    "obstacle_refinement": obs_refine,
                    "snappy_refinement": has_obstacles,
                    "charge_clipped_by_domain": getattr(self, "_charge_clipped_by_domain", False),
                    "charge_warnings": list(getattr(self, "_charge_warnings", [])) + list(_ref_role_warn),
                    "cells_inside_charge": None,
                    "cells_in_ignition_region": None,
                    "expected_eMesh": self._expected_emesh_list(case_dir),
                    "retries_used": 0,
                }
                # Native setRefinedFields path: refineInternal handles inner
                # charge refinement; no manual topoSet/refineMesh stages.
                mode["startup_refinement_levels"] = 0
                mode["remaining_inside_levels"] = 0
                mode["use_charge_interior_refinement"] = False
                mode["inside_levels"] = int(init_plan.seed_effective)
                mode["capture_levels"] = 0
                mode["charge_levels"] = 0
                mode["outside_levels"] = 0
                mode["charge_capture_impossible_message"] = None
                mode["envelope_empty_message"] = None
                mode["charge_region_empty_message"] = None
                mode["base_cell_size"] = float(getattr(inputs, "cell_size", 0.5))
                mode["charge_shape"] = getattr(inputs, "charge_shape", "Sphere")
                mode["charge_size_info"] = self._charge_size_info(inputs, dims)
                if getattr(inputs, "charge_shape", "") == "Cuboid":
                    mode["charge_geometry"] = self._cuboid_charge_geometry_meta(inputs, dims)
                mode["user_requested_inside"] = cr_req
                mode["charge_capture"] = getattr(self, "_last_charge_capture_meta", None) or {}
                mode["snappy_charge_pre_level"] = 0
                mode["internal_capture_levels"] = 0
                mode["internal_charge_levels"] = 0
                mode["attempted_refine_iterations"] = 0
                mode["realized_refinement_level"] = None
                mode["smallest_cell_near_charge"] = None
                mode["cells_inside_charge_post_refine"] = None
                mode["cells_in_ignition_region"] = None
                mode["realization_status"] = "not_run"
                mode["realization_message"] = None
                mode["domain_alignment"] = getattr(self, "_last_domain_alignment", None)
                _da_meta = mode["domain_alignment"] or {}
                _nc = _da_meta.get("n_cells_xyz")
                if _nc and len(_nc) == 3:
                    mode["base_cell_count"] = int(_nc[0]) * int(_nc[1]) * int(_nc[2])
                else:
                    mode["base_cell_count"] = None
                tr_meta = getattr(self, "_last_transition_region_meta", None)
                if tr_meta is None:
                    try:
                        ext, auto, desc = self._resolve_transition_outside_extent_m(
                            inputs, dims, max(1e-9, float(getattr(inputs, "cell_size", 0.1)))
                        )
                        tr_meta = {
                            "outside_extent_m": ext,
                            "outside_extent_auto": auto,
                            "policy_description": desc,
                            "charge_shape": getattr(inputs, "charge_shape", "Sphere"),
                            "snappy_type": None,
                        }
                    except Exception:
                        tr_meta = None
                mode["transition_region"] = tr_meta
                mode["refinement_role_warnings"] = _ref_role_warn
                mode["amr_written"] = getattr(self, "_last_amr_written_meta", None)
                _add_outer, _level_str = self._charge_outer_refine_levels(inputs)
                _outer_level = None
                if _level_str:
                    try:
                        _outer_level = int(_level_str.strip().split()[0])
                    except ValueError:
                        _outer_level = None
                # Single mode-inside level: mirror as min=max for legacy metadata consumers.
                _outer_min = _outer_max = _outer_level
                _smm = build_startup_mesh_metadata(
                    inputs,
                    dims,
                    charge_capture=mode.get("charge_capture"),
                    base_cell_count=mode.get("base_cell_count"),
                    base_cell_size_m=float(mode.get("base_cell_size") or getattr(inputs, "cell_size", 0.5)),
                    charge_shape=str(mode.get("charge_shape") or getattr(inputs, "charge_shape", "Sphere")),
                    seed_requested=int(cr_req),
                    seed_effective=int(cr_dict) if init_plan.uses_set_refined_fields else 0,
                    uses_set_refined_fields=init_plan.uses_set_refined_fields,
                    set_cmd=str(mode.get("set_cmd") or ""),
                    charge_refine_outer_enabled=bool(_add_outer),
                    outer_snappy_level_min=_outer_min,
                    outer_snappy_level_max=_outer_max,
                    amr_written=mode.get("amr_written"),
                    transition_region=mode.get("transition_region"),
                    nominal_mass_kg=float(getattr(inputs, "mass_kg", 0.0) or 0.0),
                )
                _smm["charge_seed_plan"] = {
                    "mode": seed_plan.mode,
                    "level_requested": int(seed_plan.level_requested),
                    "level_effective": int(seed_plan.level_effective),
                    "target_cells": int(seed_plan.target_cells),
                    "achieved_cells": float(seed_plan.achieved_cells),
                    "is_safe": bool(seed_plan.is_safe),
                    "independence_note": seed_plan.independence_note,
                    "reason": seed_plan.reason,
                }
                mode["startup_mesh_metadata"] = _smm
                _existing_warn = set(mode.get("charge_warnings") or [])
                for _wflat in flatten_warnings_for_charge_warnings(_smm):
                    if _wflat not in _existing_warn:
                        mode["charge_warnings"].append(_wflat)
                        _existing_warn.add(_wflat)
                _legacy_mig = getattr(inputs, "charge_outer_legacy_migration_warning", None)
                if _legacy_mig and str(_legacy_mig) not in _existing_warn:
                    mode["charge_warnings"].append(str(_legacy_mig))
                self._write_text(mode_path, json.dumps(mode, indent=2))

            # Create case.foam for ParaView compatibility
            import pathlib
            pathlib.Path(case_dir, "case.foam").touch()
            
            return case_dir
        except (OSError, IOError) as e:
            raise RuntimeError(f"Failed to write case files: {e}") from e
        except ValueError as e:
            raise
        except Exception as e:
            raise RuntimeError(f"3D case generation failed: {e}") from e


    def _write_remap_radial_script(
        self, case_dir: str, source_case_linux: str, source_time: str, origin: tuple,
    ) -> None:
        """Write remap_radial.py into the case root for Autodyn-style radial remap from 1D."""
        ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        snap_src = os.path.join(here, "remap_snapshot_1d.py")
        if os.path.isfile(snap_src):
            shutil.copyfile(snap_src, os.path.join(case_dir, "remap_snapshot_1d.py"))
        fields_src = os.path.join(here, "remap_fields_2d.py")
        if os.path.isfile(fields_src):
            shutil.copyfile(fields_src, os.path.join(case_dir, "remap_fields_2d.py"))
        script = _REMAP_RADIAL_SCRIPT.format(
            source_case=repr(source_case_linux),
            source_time=repr(source_time),
            origin_x=ox, origin_y=oy, origin_z=oz,
            post_detonation=repr(False),
        )
        self._write_text(os.path.join(case_dir, "remap_radial.py"), script)
