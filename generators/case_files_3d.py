"""3D initial, constant, and system case files."""

import os
from typing import Dict, Any, Optional, Tuple
from initialization_plan import build_initialization_plan
from domain.boundaries import boundary_block_3d
from domain.explosives import jwl_eos_3d
from domain.gauges import probes_block_3d
from domain.schemes import fv_schemes_body, fv_solution_body
from models import SOURCE_MODEL_JWL, CaseInputs3D
from output_options import extra_function_objects, obstacle_monitor_block, section_plane_point, surfaces_vtk_block
import jwl_activation_energy as jwl_act

class CaseFiles3DMixin:
    def _amr_error_estimator_lines(self, inputs: CaseInputs3D) -> Tuple[str, str]:
        """Return (errorEstimator line, optional scaledDeltaField / follow-up lines) for dynamicMeshDict."""
        raw = (getattr(inputs, "refine_indicator_field", None) or "densityGradient").strip()
        key = raw.lower().replace(" ", "").replace("_", "")
        if key in ("pressuregradient", "pressure", "p"):
            self._charge_warnings.append(
                "AMR: legacy GUI value 'pressureGradient' is not a valid blastFoam errorEstimator keyword; "
                "using blastFoam scaledDelta with scaledDeltaField p."
            )
            key = "scaleddeltap"
        if key in ("scaleddeltap", "scaleddelta(p)", "scaledeltap"):
            return (
                "errorEstimator  scaledDelta;\n",
                "scaledDeltaField p;\n\n",
            )
        if key in ("scaleddeltarho", "scaledeltarho"):
            return (
                "errorEstimator  scaledDelta;\n",
                "scaledDeltaField rho;\n\n",
            )
        if key in ("densitygradient", "density", ""):
            return ("errorEstimator  densityGradient;\n", "")
        self._charge_warnings.append(
            f"AMR: unknown refine_indicator_field '{raw}'; falling back to densityGradient."
        )
        return ("errorEstimator  densityGradient;\n", "")


    def _write_initial_conditions_3d(
        self, case_dir: str, inputs: CaseInputs3D, obstacle_patch_names: Optional[list] = None
    ) -> None:
        # Write template to 0.orig/ with names p, U, T, ... (no .orig suffix).
        # Allrun does cp -r 0.orig 0, so 0/ will contain p, U, ... and blastFoam can read them.
        # When obstacles exist, snappyHexMesh adds wall patches (e.g. obs0_L_Wall_stl). We must
        # include boundaryField entries for those so 0/ matches the mesh after snappy.
        zero_dir = os.path.join(case_dir, "0.orig")
        obstacle_patch_names = obstacle_patch_names or []

        def get_boundary_block(val_str: str, is_vector: bool = False) -> str:
            return boundary_block_3d(
                val_str,
                is_vector=is_vector,
                boundaries=inputs.boundaries,
                obstacle_patch_names=obstacle_patch_names,
            )

        def write_field(filename: str, object_name: str, cls: str, dim: str, val: Any) -> None:
            bc_text = get_boundary_block(str(val), is_vector=False)
            content = (
                self._foam_header(object_name, cls, "0")
                + f"\ndimensions      {dim};\n\n"
                + f"internalField   uniform {val};\n\n"
                + f"{bc_text}\n"
            )
            self._write_text(os.path.join(zero_dir, filename), content)

        write_field("p", "p", "volScalarField", "[1 -1 -2 0 0 0 0]", inputs.p_atm)
        write_field("T", "T", "volScalarField", "[0 0 0 1 0 0 0]", inputs.t_atm)
        write_field("alpha.c4", "alpha.c4", "volScalarField", "[0 0 0 0 0 0 0]", 0)
        write_field("rho.c4", "rho.c4", "volScalarField", "[1 -3 0 0 0 0 0]", inputs.rho_charge)
        write_field("rho.air", "rho.air", "volScalarField", "[1 -3 0 0 0 0 0]", 1.225)

        u_val = "(0 0 0)"
        bc_text_u = get_boundary_block(u_val, is_vector=True)
        u_content = (
            self._foam_header("U", "volVectorField", "0")
            + "\ndimensions      [0 1 -1 0 0 0 0];\n\n"
            + f"internalField   uniform {u_val};\n\n"
            + f"{bc_text_u}\n"
        )
        self._write_text(os.path.join(zero_dir, "U"), u_content)


    def _write_constant_files_3d(self, case_dir: str, inputs: CaseInputs3D, dims: Dict[str, float]) -> None:
        const_dir = os.path.join(case_dir, "constant")
        self._write_text(os.path.join(const_dir, "turbulenceProperties"), 
                         self._foam_header("turbulenceProperties", "dictionary", "constant") + "simulationType laminar;\n")
        
        # Dynamic mesh (AMR) only when enable_dyn_refine is explicitly True and not UNSET (no legacy fallback).
        prov = getattr(inputs, "provenance", {}) or {}
        use_dyn = (
            getattr(inputs, "enable_dyn_refine", None) is True
            and prov.get("enable_dyn_refine") != "UNSET"
        )
        if use_dyn:
            # building3D uses maxRefinement 1 (moving refinement front). Default 1 unless user/loaded set.
            outer_lvl = getattr(inputs, "dyn_refine_max", None) or getattr(inputs, "charge_outer_refine_max", None)
            outer_lvl = max(1, int(outer_lvl) if outer_lvl is not None else 1)
            ref_int = getattr(inputs, "refine_interval", 3)
            lower_ref = getattr(inputs, "lower_refine_threshold", 0.1)
            unref = getattr(inputs, "unrefine_threshold", 0.1)
            n_buf_dyn = getattr(inputs, "n_buffer_layers_dynamic", 2)
            enable_bal = getattr(inputs, "enable_balancing", False)
            max_cells = getattr(inputs, "dynamic_max_cells", 200000000)
            err_head, err_extra = self._amr_error_estimator_lines(inputs)
            # Only write maxCells / enableBalancing when they differ from defaults so the generated
            # dict matches the building3D reference (which omits both keys).
            optional_keys = ""
            if max_cells != 200000000:
                optional_keys += f"maxCells       {max_cells};\n"
            if enable_bal:
                optional_keys += f"enableBalancing {str(enable_bal).lower()};\n"
                # blastFoam user guide: loadBalance { balance yes; balanceInterval N; }
                bal_int = getattr(inputs, "balance_interval", None)
                bi = int(bal_int) if bal_int is not None else 10
                optional_keys += (
                    "loadBalance\n{\n"
                    "    balance yes;\n"
                    f"    balanceInterval {bi};\n"
                    "}\n"
                )
            bu = getattr(inputs, "begin_unrefine", None)
            if bu is not None:
                optional_keys += f"beginUnrefine   {float(bu)};\n"
            url = getattr(inputs, "upper_refine_level", None)
            if url is not None:
                optional_keys += f"upperRefineLevel {float(url)};\n"
            uul = getattr(inputs, "upper_unrefine_level", None)
            if uul is not None:
                optional_keys += f"upperUnrefineLevel {float(uul)};\n"
            mesh_content = f"""
dynamicFvMesh   adaptiveFvMesh;
{err_head}{err_extra}refineInterval  {ref_int};
lowerRefineLevel {lower_ref};
unrefineLevel   {unref};
nBufferLayers   {n_buf_dyn};
maxRefinement   {outer_lvl};
dumpLevel      true;
{optional_keys}"""
            self._last_amr_written_meta = {
                "errorEstimator_line": err_head.strip(),
                "maxRefinement": int(outer_lvl),
                "refineInterval": int(ref_int),
                "lowerRefineLevel": float(lower_ref),
                "unrefineLevel": float(unref),
                "maxCells": int(max_cells),
                "beginUnrefine": getattr(inputs, "begin_unrefine", None),
                "upperRefineLevel": getattr(inputs, "upper_refine_level", None),
                "upperUnrefineLevel": getattr(inputs, "upper_unrefine_level", None),
                "enableBalancing": bool(enable_bal),
                "balanceInterval": (
                    int(getattr(inputs, "balance_interval", None) or 10) if enable_bal else None
                ),
                "uses_scaled_delta_pressure": "scaledDelta" in err_head,
            }
        else:
            mesh_content = "dynamicFvMesh staticFvMesh;\n"
            self._last_amr_written_meta = None

        self._write_text(os.path.join(const_dir, "dynamicMeshDict"),
                         self._foam_header("dynamicMeshDict", "dictionary", "constant") + mesh_content)

        # Single initiation point: user initiation_point if provided else charge_center (non-remap and remap both use points)
        init_pt = getattr(inputs, "initiation_point", None)
        if init_pt is None or (isinstance(init_pt, (list, tuple)) and len(init_pt) < 3):
            init_pt = inputs.charge_center
        # Canonical material catalog shared with dimensional workflows.
        # Density/energy completeness is enforced here. jwl_parameters validates
        # JWL-specific Custom keys inside the phaseProperties builder.
        from material_validation import validate_required_values

        validate_required_values(inputs).raise_if_invalid()

        remap_enabled = getattr(inputs, "remap_enabled", False)
        R_charge = dims.get("radius", 0.05)
        cell_size = max(getattr(inputs, "cell_size", 0.1), 1e-9)
        refine_max = max(0, getattr(inputs, "refine_max", 0))
        # In Fixed Mesh (no AMR) the mesh is not refined, so smallest cell = cell_size.
        # For Dyn Mesh, the AMR max level is controlled solely by refine_max (the AMR field
        # threshold setting), independent of the static charge initialization refinement.
        enable_dyn = getattr(inputs, "enable_dyn_refine", None)
        effective_refine = refine_max if enable_dyn else 0
        smallest_cell = cell_size / (2.0 ** effective_refine)
        self._last_smallest_cell_near_charge = smallest_cell
        user_ign = getattr(inputs, "ignition_radius", None)
        if user_ign is None or user_ign <= 0:
            user_ign = min(0.05, max(0.01, 0.2 * R_charge))
            ign_radius = max(user_ign, 3.0 * smallest_cell)
        else:
            # Explicit loaded/user value gets full priority.
            user_ign = float(user_ign)
            ign_radius = user_ign
        ignition_mode = getattr(inputs, "ignition_mode", "Center of Charge")
        use_com = (ignition_mode == "Center of Charge") and not remap_enabled
        if remap_enabled:
            remap_origin = getattr(inputs, "remap_origin", (0.0, 0.0, 0.0))
            ox, oy, oz = float(remap_origin[0]), float(remap_origin[1]), float(remap_origin[2])
            if ox == 0 and oy == 0 and oz == 0:
                ox = 0.001
            ign_radius = 0.05
            use_com = False
        else:
            ox, oy, oz = float(init_pt[0]), float(init_pt[1]), float(init_pt[2])
            # Clamp initiation point to domain interior (partial-charge / ground cases)
            min_x, min_y, min_z = inputs.min_point
            max_x, max_y, max_z = inputs.max_point
            margin = 1e-6
            ox = max(min_x + margin, min(max_x - margin, ox))
            oy = max(min_y + margin, min(max_y - margin, oy))
            oz = max(min_z + margin, min(max_z - margin, oz))
        self._last_initiation_radius_effective = ign_radius
        self._last_initiation_radius_requested = user_ign

        pp_content = self._foam_header("phaseProperties", "dictionary", location="constant") + jwl_eos_3d(
            material_name=inputs.material_name,
            material_props=getattr(inputs, "material_props", None),
            rho_charge=inputs.rho_charge,
            energy_j_per_kg=inputs.energy_j_per_kg,
            p_atm=inputs.p_atm,
            remap_enabled=remap_enabled,
            use_com=use_com,
            point=(ox, oy, oz),
            ign_radius=ign_radius,
            thermo_model=getattr(inputs, "thermo_model", None),
            eos_model=getattr(inputs, "eos_model", None),
            activation_model_ui=getattr(inputs, "activation_model_ui", None),
            thermo_model_air=getattr(inputs, "thermo_model_air", None),
        )
        self._write_text(os.path.join(const_dir, "phaseProperties"), pp_content)
        jwl_act.write_jwl_energy_audit(
            case_dir,
            jwl_act.v2_activation(
                float(inputs.energy_j_per_kg),
                float(inputs.rho_charge),
                material_name=str(inputs.material_name or ""),
                dimension="3D",
            ),
            mass_kg=float(inputs.mass_kg),
        )


    def _write_system_files_3d(
        self, case_dir: str, inputs: CaseInputs3D, dims: Dict[str, float],
        remap_start_time: Optional[str] = None,
        use_set_refined_allrun: bool = True,
        use_seed_bubble: bool = False,
    ) -> None:
        sys_dir = os.path.join(case_dir, "system")
        remap_enabled = getattr(inputs, "remap_enabled", False)
        inside_level = max(0, int(build_initialization_plan(inputs).seed_effective))
        # Two-stage flow: (1) capture envelope refinement (topoSet captureEnvelope + refineMesh) then (2) exact charge fill (setFieldsDict true geometry only).
        self._startup_refinement_levels = 0
        self._remaining_inside_levels = inside_level
        self._startup_refinement_log = None
        self._startup_refinement_message = None
        self._charge_capture_impossible_message = None  # not set for envelope flow; envelope guarantees capture
        self._envelope_empty_message = (
            "Capture envelope is empty. After snappyHexMesh the mesh has no cell centres inside the charge region, "
            "so charge capture cannot proceed. Increase Charge pre-refinement (Inside) or reduce base Cell Size, then try again."
        )
        self._charge_region_empty_message = (
            "True charge region has no cells (no cell centres inside charge after capture refinement). "
            "Reduce base Cell Size or increase Inside so the charge is captured."
        )
        self._charge_outer_refine_max = 0
        self._capture_levels = 0
        self._charge_levels = 0
        self._snappy_pre_level = 0
        if not remap_enabled:
            # Native flow (matches BlastFoam ``building3D`` reference):
            #   setRefinedFields reads setFieldsDict and, for any region with
            #   ``refineInternal yes; level N;``, adaptively refines the mesh until
            #   level ``N`` is reached inside the region AND sets the field — in one
            #   pass.  This works even when the charge is much smaller than a base
            #   cell (no manual topoSet+refineMesh capture loop required).
            sf = self._build_set_fields_dict_3d(
                inputs, dims, override_charge_refinement_level=None,
            )
            self._write_text(os.path.join(sys_dir, "setFieldsDict"), sf)
            # Inner initialization refinement is owned by setRefinedFields → no
            # manual topoSet/refineMesh capture or charge stages, no envelope dicts.
            self._capture_levels = 0
            self._charge_levels = 0
            self._snappy_pre_level = 0
            self._remaining_inside_levels = inside_level
            self._charge_capture_impossible_message = None
            self._envelope_empty_message = None
            self._charge_region_empty_message = None
            # Stage D — outer transition handled by snappy chargeRefineOuter geometry.
            self._charge_outer_refine_max = 0
        else:
            self._write_text(os.path.join(sys_dir, "setFieldsDict"), self._build_set_fields_dict_3d(inputs, dims or {}, None))

        app_name = "blastFoam"
        # Fresh runs: start at time 0. Restart/remap: startFrom latestTime and set startTime in controlDict or use -time.
        if remap_enabled and remap_start_time:
            start_from = "latestTime"
            start_time_val = str(remap_start_time)
        else:
            start_from = "startTime"
            start_time_val = "0"

        cd_lines = [
            self._foam_header("controlDict", "dictionary", "system"),
            f"application     {app_name};",
            "",
            f"startFrom       {start_from};",
            f"startTime       {start_time_val};",
            "stopAt          endTime;",
            f"endTime         {inputs.end_time_s};",
            "",
            f"deltaT          {inputs.delta_t};",
            "adjustTimeStep  yes;",
            f"maxCo            {getattr(inputs, 'cfl_value', 0.5)};",
            "maxDeltaT       1;",
            "",
        ]
        wc_type = getattr(inputs, "write_control_type", "timeStep")
        if wc_type == "adjustableRunTime":
            w_interval = getattr(inputs, "write_interval_time", 5e-5)
            cd_lines.append("writeControl    adjustableRunTime;")
            cd_lines.append(f"writeInterval   {w_interval};")
        else:
            cd_lines.append("writeControl    timeStep;")
            cd_lines.append(f"writeInterval   {inputs.write_interval_steps};")
        cycle_w = (
            int(getattr(inputs, "cycle_write", 0))
            if bool(getattr(inputs, "keep_openfoam_time_folders", False))
            else 0
        )
        cd_lines += [
            f"cycleWrite      {cycle_w};",
            "purgeWrite      0;",  # Keep all time directories (0 = unlimited)
            "",
            "writeFormat     ascii;",
            "writePrecision  6;",
            "writeCompression off;",
            "",
            "timeFormat      general;",
            "timePrecision   12;",
            "runTimeModifiable true;",
            "",
            "// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //",
        ]
        probe_pts = list(getattr(inputs, "probe_points", ()) or ())
        if getattr(inputs, "relief_enabled", False):
            from validation.burst_panel import relief_side_points

            sides = relief_side_points(inputs.min_point, inputs.max_point, inputs.cell_size)
            for extra in (sides["upstream"], sides["downstream"]):
                if not any(
                    abs(float(pt[0]) - extra[0]) < 0.25 * float(inputs.cell_size)
                    and abs(float(pt[1]) - extra[1]) < 0.25 * float(inputs.cell_size)
                    and abs(float(pt[2]) - extra[2]) < 0.25 * float(inputs.cell_size)
                    for pt in probe_pts
                ):
                    probe_pts.append(extra)
        probe_pts = tuple(probe_pts)
        amr_mesh = getattr(inputs, "enable_dyn_refine", None) is True
        probe_fields = tuple(getattr(inputs, "probe_fields", ("p",)) or ("p",))
        if "p" not in probe_fields:
            probe_fields = ("p",) + probe_fields
        want_impulse = "impulse" in probe_fields
        want_dyn = "dynamicPressure" in probe_fields
        peaks = bool(getattr(inputs, "enable_post_processing", False))
        extras = extra_function_objects(
            p_atm=float(inputs.p_atm),
            impulse=want_impulse or peaks,
            overpressure=peaks or bool(getattr(inputs, "write_arrival", False)),
            dynamic_pressure=want_dyn,
            peaks=peaks and not amr_mesh,
        )
        probes_block, probe_record = probes_block_3d(
            probe_pts, probe_fields, amr=amr_mesh
        )
        if probe_record is not None:
            import json
            # LF only. Windows text mode would otherwise write CRLF and change
            # the case bytes that OpenFOAM/WSL2 and Linux keep as "\n".
            with open(
                os.path.join(case_dir, "ggui_probes.json"),
                "w",
                encoding="utf-8",
                newline="\n",
            ) as handle:
                json.dump(probe_record, handle, indent=2)
                handle.write("\n")
        surfaces_block = ""
        if (
            bool(getattr(inputs, "write_surfaces", True))
            and not getattr(inputs, "relief_enabled", False)
            and not amr_mesh
        ):
            planes = list(getattr(inputs, "surface_planes", ()) or ())
            if not planes:
                ox, oy, oz = section_plane_point(
                    (0.0, 0.0, 1.0),
                    0.5 * (float(inputs.min_point[2]) + float(inputs.max_point[2])),
                    inputs.min_point,
                    inputs.max_point,
                )
                planes = [("midXY", ox, oy, oz, 0.0, 0.0, 1.0)]
            patches = []
            if getattr(inputs, "obstacles", None):
                patches = self._get_obstacle_patch_names(inputs)
            section_fields = tuple(getattr(inputs, "section_fields", ()) or ()) or ("p",)
            obstacle_fields = tuple(getattr(inputs, "obstacle_fields", ()) or ())
            write_oid = bool(getattr(inputs, "write_obstacle_id", False))
            write_arrival = bool(getattr(inputs, "write_arrival", False))
            if write_arrival and "overpressure" not in obstacle_fields:
                obstacle_fields = obstacle_fields + ("overpressure",)
            sections_part = surfaces_vtk_block(
                name="sectionsVTK",
                by_time=wc_type == "adjustableRunTime",
                interval_time=float(getattr(inputs, "write_interval_time", 5e-5)),
                interval_steps=int(getattr(inputs, "write_interval_steps", 100)),
                fields=section_fields,
                planes=planes,
                patches=(),
            )
            obstacles_part = ""
            if patches and (obstacle_fields or write_oid or write_arrival):
                obstacles_part = surfaces_vtk_block(
                    name="obstaclesVTK",
                    by_time=wc_type == "adjustableRunTime",
                    interval_time=float(getattr(inputs, "write_interval_time", 5e-5)),
                    interval_steps=int(getattr(inputs, "write_interval_steps", 100)),
                    fields=obstacle_fields or ("p",),
                    planes=(),
                    patches=patches,
                )
            arrival_part = obstacle_monitor_block(patches) if write_arrival and patches else ""
            surfaces_block = sections_part + obstacles_part + arrival_part
            if write_oid and patches:
                id_lines = "\n".join(f"{name}    {i + 1};" for i, name in enumerate(patches))
                self._write_text(
                    os.path.join(case_dir, "obstacleIds"),
                    self._foam_header("obstacleIds", "dictionary", "") + id_lines + "\n",
                )
        if extras or probes_block or surfaces_block:
            cd_lines += [
                "functions",
                "{",
                extras.rstrip("\n") + ("\n" if extras else ""),
                probes_block.rstrip("\n"),
                surfaces_block.rstrip("\n"),
                "};",
            ]
        cd_lines += [
            "",
            "// ************************************************************************* //",
        ]
        self._write_text(os.path.join(sys_dir, "controlDict"), "\n".join(cd_lines))

        self._write_text(
            os.path.join(sys_dir, "fvSolution"),
            self._foam_header("fvSolution", "dictionary", "system")
            + fv_solution_body("3D", SOURCE_MODEL_JWL),
        )
        self._write_text(
            os.path.join(sys_dir, "fvSchemes"),
            self._foam_header("fvSchemes", "dictionary", "system")
            + fv_schemes_body("3D", SOURCE_MODEL_JWL),
        )
        
        n_cores = max(1, inputs.cores)
        method = getattr(inputs, "decomposition_method", None) or "scotch"
        simple_n = getattr(inputs, "decomposition_simple_n", None)
        if simple_n is None:
            n1 = n2 = n3 = 1
            if n_cores >= 8:
                n1, n2, n3 = 2, 2, n_cores // 4
            elif n_cores >= 4:
                n1, n2, n3 = 2, 2, 1
            elif n_cores >= 2:
                n1, n2, n3 = 2, 1, 1
            if n1 * n2 * n3 != n_cores:
                n3 = max(1, n_cores // (n1 * n2))
            simple_n = (n1, n2, n3)
        delta = getattr(inputs, "decomposition_simple_delta", None)
        if delta is None:
            delta = 0.001
        decomp = (
            self._foam_header("decomposeParDict", "dictionary", "system")
            + f"numberOfSubdomains {n_cores};\n\n"
            + f"method         {method};\n\n"
            + "simpleCoeffs\n{\n"
            + f"    n               ( {simple_n[0]} {simple_n[1]} {simple_n[2]} );\n"
            + f"    delta           {delta};\n"
            + "}\n\n"
            + "distributed     no;\n\n"
            + "roots           ( );\n\n"
            + "// ************************************************************************* //\n"
        )
        self._write_text(os.path.join(sys_dir, "decomposeParDict"), decomp)
