"""OpenFOAM/blastFoam case generator for an r-z axisymmetric wedge."""
from __future__ import annotations

import json
import math
import os
import pathlib
import re
import shutil
from dataclasses import asdict
from typing import Dict

from axisymmetric_2d import (
    DIRECT_SOURCE,
    DYNAMIC_MESH,
    validate_case_inputs_2d,
)
from atmosphere import ambient_state
from generators.base import ALPHA_C4_CHECK_SCRIPT, BaseGenerator
from charge_capture import CAPTURE_CELL_SAFETY, auto_charge_capture_radius_m
import jwl_activation_energy as jwl_act
from domain.boundaries import scalar_boundary_2d, vector_boundary_2d
from domain.explosives import jwl_eos_2d
from domain.gauges import probes_block_2d
from domain.schemes import fv_schemes_body, fv_solution_body
from material_validation import validate_required_values
from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL
from models_2d import CaseInputs2D, HOB_SOURCE_USER_TARGET, written_end_time_s
from output_options import REMAP_2D_FILENAME, extra_function_objects
from path_utils import win_to_wsl_path
from remap_fields_2d import charge_center_xyz, remap_region_metadata
from remap_handoff_1d import (
    merge_target_handoff,
    read_handoff_metadata,
    write_handoff_metadata,
)
from remap_snapshot_1d import canonical_case_path, resolve_remap_source
from validation.auto_points import FO_2D_VALIDATION, plan_2d, runtime_logical_dpi_x, stamp_plan
from validation.kb_propagation import copied_1d2d_radius_m
from validation.remap_timing import build_remap_timing, remap_timing_from_mapping
from validation.sampling_io import write_sampling_plan
from completion_1d import (
    COMPLETION_FILENAME_2D,
    RUN_MODE_TERMINATE,
    completion_path_2d,
    initial_completion_record,
    write_2d_wave_stop,
)


WEDGE_HALF_ANGLE_DEG = 5.0  # exact blastFoam 6.2.0 axisymmetricCharge convention


def wedge_outer_face_x(radius: float, half_angle_deg: float = WEDGE_HALF_ANGLE_DEG) -> float:
    """Cartesian x of the flat outer face. It is R*cos(wedge), inside the nominal radius."""
    return max(float(radius), 0.0) * math.cos(math.radians(float(half_angle_deg)))


def terminate_probe_point(
    radius: float,
    height: float,
    cell_size: float,
    height_of_burst: float,
) -> tuple:
    """Point in the last radial cell, on the wedge mid-plane, at the burst height.

    A probe at ``(R - 0.5*dx, z, 0)`` is outside the mesh when ``0.5*dx`` is
    smaller than ``R*(1-cos(wedge))``. OpenFOAM then writes GREAT and Terminate
    never sees the wave.
    """
    outer_x = wedge_outer_face_x(radius)
    cell = float(cell_size or 0.0)
    inset = 0.5 * cell if cell > 0.0 else max(outer_x * 1e-4, 1e-6)
    probe_x = outer_x - inset
    if probe_x <= max(inset * 0.25, 1e-9):
        probe_x = max(outer_x * 0.5, 1e-6)
    y_lo, y_hi = _terminate_height_limits(height, inset)
    probe_y = min(max(float(height_of_burst), y_lo), y_hi)
    return probe_x, probe_y, 0.0


def terminate_probe_rake(
    radius: float,
    height: float,
    cell_size: float,
    height_of_burst: float,
    count: int = 8,
) -> list:
    """Vertical probes on the last radial cell, from near the ground to just below the top.

    The ground sample catches the Mach stem. The burst height is included.
    Nothing sits on the top boundary: Terminate stops only when the wave
    reaches the outer radius.
    """
    probe_x, hob_y, probe_z = terminate_probe_point(
        radius, height, cell_size, height_of_burst
    )
    cell = float(cell_size or 0.0)
    inset = 0.5 * cell if cell > 0.0 else max(abs(probe_x) * 1e-4, 1e-6)
    y_lo, y_hi = _terminate_height_limits(height, inset)
    samples = max(7, min(9, int(count or 8)))
    if y_hi <= y_lo + 1e-12:
        heights = [y_lo]
    else:
        heights = [
            y_lo + (y_hi - y_lo) * i / float(samples - 1)
            for i in range(samples)
        ]
    heights.append(hob_y)
    unique = []
    gap = max(inset * 0.25, 1e-8)
    for y in sorted(float(value) for value in heights):
        if unique and abs(y - unique[-1]) <= gap:
            continue
        unique.append(min(max(y, y_lo), y_hi))
    return [(probe_x, y, probe_z) for y in unique]


def _terminate_height_limits(height: float, inset: float) -> tuple:
    span = max(float(height), 0.0)
    y_lo = min(max(float(inset), 0.0), span) if span > 0.0 else 0.0
    y_hi = max(span - float(inset), y_lo)
    return y_lo, y_hi


def ensure_2d_terminate_probe(case_dir: str) -> bool:
    """Rewrite a Terminate watchdog as a rake on the outer radial face.

    Called before the solver starts. OpenFOAM locates probes only at startup,
    so a single point left outside the wedge, or only at the burst height,
    would miss the ground Mach stem.
    """
    from completion_1d import is_terminate_mode, read_2d_wave_stop, write_2d_wave_stop

    if not case_dir:
        return False
    record = read_2d_wave_stop(case_dir)
    if record is None or not is_terminate_mode(record):
        return False
    radius, height, cell, hob = _terminate_geometry(case_dir)
    if radius is None:
        return False
    points = terminate_probe_rake(radius, height, cell, hob)
    probe_x, probe_y, probe_z = terminate_probe_point(radius, height, cell, hob)
    cd_path = os.path.join(case_dir, "system", "controlDict")
    try:
        with open(cd_path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return False
    updated = _replace_watchdog_probes(text, points)
    if updated == text:
        return False
    with open(cd_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(updated)
    record.requested_stop_radius_m = math.hypot(probe_x, probe_y)
    record.probe_location = f"{probe_x:.12g} {probe_y:.12g} {probe_z:.12g}"
    record.probe_radius_m = record.requested_stop_radius_m
    record.probe_function_object = record.probe_function_object or "watchdog2d"
    write_2d_wave_stop(case_dir, record)
    return True


def _terminate_geometry(case_dir: str):
    meta_path = os.path.join(case_dir, "case_2d.json")
    try:
        with open(meta_path, encoding="utf-8") as handle:
            meta = json.load(handle)
    except (OSError, json.JSONDecodeError, TypeError):
        meta = {}
    domain = meta.get("domain") if isinstance(meta, dict) else None
    if not isinstance(domain, dict):
        domain = {}
    try:
        radius = float(domain.get("effective_radius"))
    except (TypeError, ValueError):
        radius = None
    try:
        height = float(domain.get("effective_height") or 0.0)
    except (TypeError, ValueError):
        height = 0.0
    try:
        cell = float(domain.get("cell_size") or 0.0)
    except (TypeError, ValueError):
        cell = 0.0
    try:
        hob = float(meta.get("height_of_burst_m") or 0.0) if isinstance(meta, dict) else 0.0
    except (TypeError, ValueError):
        hob = 0.0
    if radius is None or radius <= 0.0:
        radius = _radius_from_block_mesh(case_dir)
    return radius, height, cell, hob


def _radius_from_block_mesh(case_dir: str):
    path = os.path.join(case_dir, "system", "blockMeshDict")
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except OSError:
        return None
    numbers = []
    for match in re.finditer(r"\(\s*([0-9eE.+\-]+)\s+[0-9eE.+\-]+\s+[0-9eE.+\-]+\s*\)", text):
        try:
            numbers.append(abs(float(match.group(1))))
        except ValueError:
            continue
    if not numbers:
        return None
    outer_x = max(numbers)
    cosine = math.cos(math.radians(WEDGE_HALF_ANGLE_DEG))
    if cosine <= 1e-9:
        return None
    return outer_x / cosine


def _replace_watchdog_probes(text: str, points: list) -> str:
    match = re.search(
        r"(watchdog2d\s*\{.*?probeLocations\s*)\((.*?)\)\s*;",
        text,
        flags=re.DOTALL,
    )
    if match is None or not points:
        return text
    existing = [
        (float(x), float(y), float(z))
        for x, y, z in re.findall(
            r"\(\s*([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\s*\)",
            match.group(2),
        )
    ]
    wanted = [(float(x), float(y), float(z)) for x, y, z in points]
    if len(existing) == len(wanted) and all(
        abs(a - b) <= 1e-8
        for left, right in zip(existing, wanted)
        for a, b in zip(left, right)
    ):
        return text
    body = "\n".join(
        f"            ({x:.12g} {y:.12g} {z:.12g})" for x, y, z in wanted
    )
    return text[: match.end(1)] + "(\n" + body + "\n        );" + text[match.end() :]


class Generator2D(BaseGenerator):
    """Generate static or adaptive axisymmetric blastFoam cases."""

    def __init__(self, base_path: str, openfoam_bashrc: str = "/opt/openfoam9/etc/bashrc"):
        super().__init__(base_path)
        self.openfoam_bashrc = openfoam_bashrc

    def generate(self, case_name: str, inputs: CaseInputs2D) -> str:
        ambient_state(inputs.p_atm, inputs.t_atm)  # validate before creating files
        validate_required_values(
            inputs,
            undefined_keys=getattr(inputs, "undefined_keys", ()) or (),
            require_imported_physics=bool(getattr(inputs, "undefined_keys", ())),
        ).raise_if_invalid()
        checked = validate_case_inputs_2d(inputs).require_valid()
        assert checked.domain is not None
        case_dir = self.create_case_dirs(case_name)
        self._write_block_mesh(case_dir, checked.domain)
        self._write_initial_fields(case_dir, inputs)
        self._write_phase_properties(case_dir, inputs)
        self._write_dynamic_mesh(case_dir, inputs)
        self._write_set_fields(case_dir, inputs, checked)
        self._write_system_files(case_dir, inputs)
        if inputs.initialization_source != DIRECT_SOURCE:
            self._write_remap_scripts(case_dir, inputs)
        self._write_scripts_2d(case_dir, inputs)
        self._write_metadata(case_dir, inputs, checked)
        pathlib.Path(case_dir, "case.foam").touch()
        return case_dir

    def initialization_command(self, inputs: CaseInputs2D) -> str:
        """Command used by the GUI to initialize, without starting blastFoam.

        setRefinedFields is used only when Dynamic Mesh startup seed level > 0.
        Effective Auto seed L0 (already resolved base mesh) must use setFields;
        otherwise setRefinedFields aborts with "Maximum refinement could not be
        determined" when no region level/maxRefinement is present.
        """
        restore = "rm -rf 0 && cp -r 0.orig 0"
        internal_patch = (
            " && addEmptyPatch internalPatch internal -overwrite"
            if inputs.mesh_mode == DYNAMIC_MESH and inputs.cores > 1
            else ""
        )
        if inputs.initialization_source == DIRECT_SOURCE:
            checked = validate_case_inputs_2d(inputs)
            if self._direct_is_ideal_gas(inputs):
                # Single-phase gas has no alpha.c4 and no explosive seed region.
                return (
                    f"{restore} && blockMesh && setFields{internal_patch} && checkMesh"
                )
            seed_level = (
                checked.seed_plan.level_effective
                if checked.seed_plan is not None
                else 0
            )
            use_refined = inputs.mesh_mode == DYNAMIC_MESH and int(seed_level) > 0
            setter = "setRefinedFields" if use_refined else "setFields"
            return (
                f"{restore} && blockMesh && {setter}{internal_patch} && "
                "bash ./check_alpha_c4.sh && checkMesh"
            )
        # Radial remap about the user HOB: sample the 1D profile at
        # r_source = hypot(r, z - HOB). Do not use rotateFields, which maps
        # from the origin [0, 0, 0] and leaves an elevated charge on the ground.
        # python3 is last so `set -e` stops Allrun when the planter fails.
        # A failing command earlier in an && list does not abort the script.
        base = (
            f"{restore} && blockMesh && postProcess -func writeCellCentres "
            "&& checkMesh"
        )
        return base + internal_patch + " && python3 remap_2d.py"

    def _write_remap_scripts(self, case_dir: str, inputs: CaseInputs2D) -> None:
        from remap_runtime import copy_remap_runtime
        copy_remap_runtime(case_dir)
        source = win_to_wsl_path(inputs.mapping.case_path)
        source_time = (
            inputs.mapping.specific_time
            if str(getattr(inputs.mapping, "time_mode", "") or "") == "specific"
            else "latest"
        )
        if not source_time or source_time in ("latestTime", "latesttime"):
            source_time = "latest"
        hob = float(inputs.height_of_burst)
        mapped = float(getattr(inputs.mapping, "mapped_radius", 0.0) or 0.0)
        driver = (
            "#!/usr/bin/env python3\n"
            "from remap_fields_2d import run_case_remap\n"
            "if __name__ == '__main__':\n"
            "    raise SystemExit(run_case_remap(\n"
            f"        source_case={source!r},\n"
            f"        source_time={source_time!r},\n"
            f"        hob={hob:.12g},\n"
            f"        mapped_radius={mapped:.12g},\n"
            "    ))\n"
        )
        self._write_text(os.path.join(case_dir, "remap_2d.py"), driver)

    def _direct_is_ideal_gas(self, inputs: CaseInputs2D) -> bool:
        """Direct Ideal-Gas does not consult a linked 1D case."""
        if inputs.initialization_source != DIRECT_SOURCE:
            return False
        from models import is_ideal_gas_source

        return is_ideal_gas_source(getattr(inputs, "source_model", None))

    def _single_phase_ideal_gas(self, inputs: CaseInputs2D) -> bool:
        return self._direct_is_ideal_gas(inputs) or self._remap_is_ideal_gas(inputs)

    def _remap_is_ideal_gas(self, inputs: CaseInputs2D) -> bool:
        """Ideal-Gas remap only when the linked 1D case is positively identified."""
        if inputs.initialization_source == DIRECT_SOURCE:
            return False
        from models import SOURCE_MODEL_IG
        from remap_snapshot_1d import positive_source_model

        found = positive_source_model(str(inputs.mapping.case_path or ""))
        if found == "conflict":
            raise ValueError(
                "Conflicting remap source model evidence; Ideal-Gas and JWL cannot be mixed."
            )
        return found == SOURCE_MODEL_IG

    def _write_block_mesh(self, case_dir: str, domain) -> None:
        """Wedge topology and orientation copied from blastFoam axisymmetricCharge."""
        angle = math.radians(WEDGE_HALF_ANGLE_DEG)
        x = domain.effective_radius * math.cos(angle)
        z = domain.effective_radius * math.sin(angle)
        h = domain.effective_height
        content = self._foam_header("blockMeshDict", "dictionary", "system") + f"""
convertToMeters 1;

vertices
(
    (0 0 0)
    ({x:.12g} 0 {-z:.12g})
    ({x:.12g} {h:.12g} {-z:.12g})
    (0 {h:.12g} 0)
    ({x:.12g} 0 {z:.12g})
    ({x:.12g} {h:.12g} {z:.12g})
);

blocks
(
    hex (0 1 2 3 0 4 5 3)
        ({domain.radial_cells} {domain.vertical_cells} 1)
        simpleGrading (1 1 1)
);

edges ();

boundary
(
    ground
    {{
        type patch;
        faces ((0 1 4 0));
    }}
    outerRadius
    {{
        type patch;
        faces ((1 2 5 4));
    }}
    top
    {{
        type patch;
        faces ((3 2 5 3));
    }}
    wedge0
    {{
        type wedge;
        faces ((0 1 2 3));
    }}
    wedge1
    {{
        type wedge;
        faces ((0 4 5 3));
    }}
);

mergePatchPairs ();
"""
        self._write_text(os.path.join(case_dir, "system", "blockMeshDict"), content)

    @staticmethod
    def _scalar_boundary(name: str, internal: float, inputs: CaseInputs2D) -> str:
        return scalar_boundary_2d(
            name,
            internal,
            inputs.bottom_boundary,
            inputs.outer_boundary,
            inputs.top_boundary,
        )

    @staticmethod
    def _vector_boundary(inputs: CaseInputs2D) -> str:
        return vector_boundary_2d(
            inputs.bottom_boundary,
            inputs.outer_boundary,
            inputs.top_boundary,
        )

    def _write_initial_fields(self, case_dir: str, inputs: CaseInputs2D) -> None:
        zero = os.path.join(case_dir, "0.orig")
        if self._single_phase_ideal_gas(inputs):
            from ig_source_state import ambient_state as ig_ambient

            state = ig_ambient(inputs.p_atm, inputs.t_atm)
            scalar_specs = (
                ("p", "[1 -1 -2 0 0 0 0]", state.p_atm),
                ("T", "[0 0 0 1 0 0 0]", state.t_atm),
                ("rho", "[1 -3 0 0 0 0 0]", state.rho),
            )
        else:
            rho_air = ambient_state(inputs.p_atm, inputs.t_atm).rho
            scalar_specs = (
                ("p", "[1 -1 -2 0 0 0 0]", inputs.p_atm),
                ("T", "[0 0 0 1 0 0 0]", inputs.t_atm),
                ("rho.c4", "[1 -3 0 0 0 0 0]", inputs.rho_charge),
                ("rho.air", "[1 -3 0 0 0 0 0]", rho_air),
                ("alpha.c4", "[0 0 0 0 0 0 0]", 0.0),
            )
        for name, dimensions, value in scalar_specs:
            content = (
                self._foam_header(name, "volScalarField", "0")
                + f"dimensions {dimensions};\ninternalField uniform {value:.12g};\n"
                + self._scalar_boundary(name, value, inputs)
            )
            self._write_text(os.path.join(zero, name), content)
        u = (
            self._foam_header("U", "volVectorField", "0")
            + "dimensions [0 1 -1 0 0 0 0];\ninternalField uniform (0 0 0);\n"
            + self._vector_boundary(inputs)
        )
        self._write_text(os.path.join(zero, "U"), u)

    def _write_phase_properties(self, case_dir: str, inputs: CaseInputs2D) -> None:
        if self._single_phase_ideal_gas(inputs):
            from ig_source_state import ambient_state as ig_ambient

            state = ig_ambient(inputs.p_atm, inputs.t_atm)
            content = self._foam_header("phaseProperties", "dictionary", "constant") + f"""
type            basic;
thermoType {{ transport const; thermo eConst; equationOfState idealGas; }}
equationOfState {{ gamma {state.gamma:.10g}; }}
specie          {{ molWeight 28.97; }}
transport       {{ mu 0; Pr 1; }}
thermodynamics  {{ Cv {state.cv:.10g}; Hf 0; }}
"""
            const = os.path.join(case_dir, "constant")
            self._write_text(os.path.join(const, "phaseProperties"), content)
            self._write_text(
                os.path.join(const, "turbulenceProperties"),
                self._foam_header("turbulenceProperties", "dictionary", "constant")
                + "simulationType laminar;\n",
            )
            return
        validate_required_values(
            inputs,
            undefined_keys=getattr(inputs, "undefined_keys", ()) or (),
        ).raise_if_invalid()
        remap = inputs.initialization_source != DIRECT_SOURCE
        # Cancel only BirchMurnaghan3::E(rho0). Cv*T stays. See bm3_reactant_energy.
        # A wedge centre-of-mass is off the axis. useCOM would light a ring,
        # not the charge centre. The detonation point stays on the axis.
        point_y = inputs.height_of_burst if remap else inputs.detonation_height
        content = self._foam_header("phaseProperties", "dictionary", "constant") + jwl_eos_2d(
            material_name=inputs.material_name,
            material_props=inputs.material_props,
            rho_charge=inputs.rho_charge,
            energy_j_per_kg=inputs.energy_j_per_kg,
            p_atm=inputs.p_atm,
            remap=remap,
            point_y=point_y,
            cell_size=inputs.cell_size,
            dyn_refine_max=inputs.dyn_refine_max,
        )
        const = os.path.join(case_dir, "constant")
        self._write_text(os.path.join(const, "phaseProperties"), content)
        self._write_text(
            os.path.join(const, "turbulenceProperties"),
            self._foam_header("turbulenceProperties", "dictionary", "constant")
            + "simulationType laminar;\n",
        )

    def _write_dynamic_mesh(self, case_dir: str, inputs: CaseInputs2D) -> None:
        if inputs.mesh_mode != DYNAMIC_MESH:
            body = "dynamicFvMesh staticFvMesh;\n"
        else:
            optional = f"maxCells {inputs.dynamic_max_cells};\n"
            if inputs.begin_unrefine is not None:
                optional += f"beginUnrefine {inputs.begin_unrefine:.12g};\n"
            if inputs.upper_refine_level is not None:
                optional += f"upperRefineLevel {inputs.upper_refine_level:.12g};\n"
            if inputs.upper_unrefine_level is not None:
                optional += f"upperUnrefineLevel {inputs.upper_unrefine_level:.12g};\n"
            if inputs.enable_balancing:
                interval = inputs.balance_interval or 10
                optional += (
                    f"balanceInterval {interval};\n"
                    "loadBalance\n{\n"
                    "    balance yes;\n"
                    "    allowableImbalance 0.2;\n"
                    "    method scotch;\n"
                    "}\n"
                )
            body = f"""dynamicFvMesh adaptiveFvMesh;
errorEstimator densityGradient;
refineInterval {inputs.refine_interval};
unrefineInterval {inputs.unrefine_interval};
lowerRefineLevel {inputs.lower_refine_threshold:.12g};
unrefineLevel {inputs.unrefine_threshold:.12g};
nBufferLayers {inputs.n_buffer_layers_dynamic};
maxRefinement {inputs.dyn_refine_max};
dumpLevel {'true' if inputs.dump_level else 'false'};
refineProbes {'true' if inputs.refine_probes else 'false'};
{optional}"""
        self._write_text(
            os.path.join(case_dir, "constant", "dynamicMeshDict"),
            self._foam_header("dynamicMeshDict", "dictionary", "constant") + body,
        )

    def _write_set_fields(self, case_dir: str, inputs: CaseInputs2D, checked) -> None:
        if self._remap_is_ideal_gas(inputs):
            content = self._foam_header("setFieldsDict", "dictionary", "system") + """
fields ();
nBufferLayers 0;
defaultFieldValues ();
regions ();
"""
            self._write_text(os.path.join(case_dir, "system", "setFieldsDict"), content)
            return
        if self._direct_is_ideal_gas(inputs):
            from ig_source_state import direct_axisymmetric_burst

            burst = direct_axisymmetric_burst(
                mass_kg=float(inputs.mass_kg),
                rho_charge=float(inputs.rho_charge),
                energy_j_per_kg=float(inputs.energy_j_per_kg),
                p_atm=float(inputs.p_atm),
                t_atm=float(inputs.t_atm),
            )
            centre_y = float(inputs.height_of_burst)
            content = self._foam_header("setFieldsDict", "dictionary", "system") + f"""
fields (p rho);
nBufferLayers 0;
defaultFieldValues (volScalarFieldValue rho {burst.rho_ambient:.12g} volScalarFieldValue p {burst.p_ambient:.12g});
regions
(
    sphereToCell
    {{
        centre (0 {centre_y:.12g} 0);
        radius {burst.radius_m:.12g};
        fieldValues (volScalarFieldValue rho {burst.rho_source:.12g} volScalarFieldValue p {burst.p_source:.12g});
    }}
);
"""
            self._write_text(os.path.join(case_dir, "system", "setFieldsDict"), content)
            return
        if inputs.initialization_source != DIRECT_SOURCE:
            regions = ""
            level = 0
        else:
            charge = checked.charge
            assert charge is not None
            level = checked.seed_plan.level_effective if checked.seed_plan else 0
            refine = (
                f"refineInternal yes; level {level};"
                if inputs.mesh_mode == DYNAMIC_MESH and level > 0
                else ""
            )
            zc = inputs.height_of_burst
            if charge.shape == "Sphere":
                r = charge.radius_m
                if refine:
                    backup = auto_charge_capture_radius_m(
                        r, inputs.cell_size, 0.0, inputs.cell_size, 1.0
                    )
                    regions = (
                        "sphericalMassToCell\n    {\n"
                        f"        rho {inputs.rho_charge:.12g}; mass {inputs.mass_kg:.12g};\n"
                        f"        centre (0 {zc:.12g} 0);\n"
                        f"        backup {{ centre (0 {zc:.12g} 0); radius {backup:.12g}; }}\n"
                        f"        {refine}\n"
                        "        fieldValues (volScalarFieldValue alpha.c4 1);\n"
                        "    }"
                    )
                else:
                    regions = (
                        f"sphereToCell {{ centre (0 {zc:.12g} 0); radius {r:.12g}; "
                        "fieldValues (volScalarFieldValue alpha.c4 1); }"
                    )
            else:
                r = charge.cylinder_radius_m
                half = charge.length_m / 2.0
                if refine:
                    backup = auto_charge_capture_radius_m(
                        r, inputs.cell_size, 0.0, inputs.cell_size, 1.0
                    )
                    backup_len = max(
                        charge.length_m,
                        2.0 * r,
                        CAPTURE_CELL_SAFETY * inputs.cell_size,
                    )
                    regions = (
                        "cylindericalMassToCell\n    {\n"
                        f"        rho {inputs.rho_charge:.12g}; mass {inputs.mass_kg:.12g};\n"
                        f"        centre (0 {zc:.12g} 0); direction (0 1 0); LbyD {inputs.charge_aspect:.12g};\n"
                        f"        backup {{ centre (0 {zc:.12g} 0); L (0 {backup_len:.12g} 0); radius {backup:.12g}; }}\n"
                        f"        {refine}\n"
                        "        fieldValues (volScalarFieldValue alpha.c4 1);\n"
                        "    }"
                    )
                else:
                    regions = (
                        "cylinderToCell { "
                        f"p1 (0 {zc - half:.12g} 0); p2 (0 {zc + half:.12g} 0); "
                        f"radius {r:.12g}; "
                        "fieldValues (volScalarFieldValue alpha.c4 1); }"
                    )
        content = self._foam_header("setFieldsDict", "dictionary", "system") + f"""
fields (alpha.c4);
nBufferLayers {inputs.buffer_layers};
defaultFieldValues (volScalarFieldValue alpha.c4 0);
regions ({regions});
"""
        self._write_text(os.path.join(case_dir, "system", "setFieldsDict"), content)

    def _write_system_files(self, case_dir: str, inputs: CaseInputs2D) -> None:
        system = os.path.join(case_dir, "system")
        ideal = self._single_phase_ideal_gas(inputs)
        source_model = SOURCE_MODEL_IG if ideal else SOURCE_MODEL_JWL
        fv_solution = self._foam_header("fvSolution", "dictionary", "system") + fv_solution_body(
            "2D", source_model
        )
        fv_schemes = self._foam_header("fvSchemes", "dictionary", "system") + fv_schemes_body(
            "2D", source_model
        )
        self._write_text(os.path.join(system, "fvSolution"), fv_solution)
        self._write_text(os.path.join(system, "fvSchemes"), fv_schemes)

        write_control = inputs.write_control_type
        write_interval = (
            inputs.write_interval_time
            if write_control == "adjustableRunTime"
            else inputs.write_interval_steps
        )
        # Pressure histories only. Probe-driven refinement is the separate
        # dynamicMeshDict Switch ``refineProbes`` (errorEstimator), which marks
        # cells at existing ``probes`` / ``blastProbes`` function-object locations.
        # There is no supported controlDict function type ``refineProbes``.
        probe_fields = list(inputs.output_fields) if inputs.output_fields else ["p"]
        if ideal:
            probe_fields = [name for name in probe_fields if name != "alpha.c4"]
        if bool(getattr(inputs, "enable_impulse", False)) and "impulse" not in probe_fields:
            probe_fields.append("impulse")
        if bool(getattr(inputs, "enable_dynamic_pressure", False)) and "dynamicPressure" not in probe_fields:
            probe_fields.append("dynamicPressure")
        val_plan = plan_2d(
            mass_kg=float(inputs.mass_kg or 0.0),
            domain_radius_m=float(inputs.radius),
            domain_height_m=float(inputs.height),
            hob_m=float(inputs.height_of_burst),
            cell_size=inputs.cell_size,
            logical_dpi_x=runtime_logical_dpi_x(),
            remap_receive_r_max=(
                copied_1d2d_radius_m(
                    source_1d_case=str(inputs.mapping.case_path or ""),
                    widget_mapped_radius=float(
                        getattr(inputs.mapping, "mapped_radius", 0.0) or 0.0
                    ),
                )
                if inputs.initialization_source != DIRECT_SOURCE
                else None
            ),
        )
        remap_timing = None
        if inputs.initialization_source != DIRECT_SOURCE:
            src_label = (
                inputs.mapping.specific_time
                if str(getattr(inputs.mapping, "time_mode", "") or "") == "specific"
                else ""
            )
            remap_timing = remap_timing_from_mapping(
                mapping_time=src_label or None,
                mapping_time_mode=getattr(inputs.mapping, "time_mode", None),
                target_time_label="0",
            )
            if remap_timing.source_physical_time is None:
                handoff = read_handoff_metadata(str(inputs.mapping.case_path or "")) or {}
                phys = handoff.get("source_physical_time")
                if phys is None:
                    phys = handoff.get("handoff_time_s")
                try:
                    phys_f = float(phys)
                except (TypeError, ValueError):
                    phys_f = None
                if phys_f is not None and phys_f == phys_f and phys_f > 0.0:
                    remap_timing = build_remap_timing(
                        source_time_label=f"{phys_f:.12g}",
                        target_time_label="0",
                    )
        val_plan = stamp_plan(
            val_plan,
            case_path=case_dir,
            cell_size=inputs.cell_size,
            hob_m=float(inputs.height_of_burst),
            domain_height_m=float(inputs.height),
            remap_receive_r_max=val_plan.remap_receive_r_max,
            remap_timing=None if remap_timing is None else remap_timing.as_dict(),
        )
        write_impulse = (
            bool(getattr(inputs, "enable_impulse", False))
            or "impulse" in probe_fields
            or bool(val_plan.points)
        )
        extras = extra_function_objects(
            p_atm=float(inputs.p_atm),
            impulse=write_impulse,
            overpressure=False,
            dynamic_pressure=bool(getattr(inputs, "enable_dynamic_pressure", False)),
            peaks=False,
        )
        remap_block = ""
        if bool(getattr(inputs, "output_remap_data", False)):
            dump_fields = "p U rho T" if ideal else "p U rho T alpha.c4"
            remap_block = f"""    remapDump
    {{
        type            writeObjects;
        libs            ("libutilityFunctionObjects.so");
        objects         ({dump_fields});
        writeControl    onEnd;
    }}
"""
        probes_block = probes_block_2d(
            [(probe.radius, probe.height) for probe in inputs.probes],
            probe_fields,
        )
        watchdog_block = self._write_outer_radius_stop(case_dir, inputs)
        validation_block = ""
        if val_plan.points:
            val_pts = [
                f"            ({pt.x:.12g} {pt.y:.12g} {pt.z:.12g})" for pt in val_plan.points
            ]
            validation_block = f"""
    {FO_2D_VALIDATION}
    {{
        type probes;
        libs ("libfieldFunctionObjects.so");
        fields (p impulse);
        writeControl timeStep;
        writeInterval 1;
        probeLocations
        (
{os.linesep.join(val_pts)}
        );
    }}
"""
        retained_cycle = (
            int(inputs.cycle_write)
            if bool(getattr(inputs, "keep_openfoam_time_folders", False))
            else 0
        )
        written_end = written_end_time_s(
            str(getattr(inputs, "stop_mode", "end_time") or "end_time"),
            float(inputs.end_time_s),
        )
        control = self._foam_header("controlDict", "dictionary", "system") + f"""
application blastFoam;
startFrom startTime;
startTime 0;
stopAt endTime;
endTime {written_end:.12g};
deltaT {inputs.delta_t:.12g};
adjustTimeStep {'yes' if inputs.adjust_time_step else 'no'};
maxCo {inputs.max_co:.12g};
writeControl {write_control};
writeInterval {write_interval};
purgeWrite {retained_cycle};
writeFormat ascii;
writePrecision 12;
writeCompression off;
timeFormat general;
timePrecision 10;
runTimeModifiable true;
functions
{{
{extras}{probes_block}{watchdog_block}{validation_block}{remap_block}}}
"""
        self._write_text(os.path.join(system, "controlDict"), control)
        if val_plan.points or val_plan.notes:
            write_sampling_plan(case_dir, val_plan)
        decompose = (
            self._foam_header("decomposeParDict", "dictionary", "system")
            + f"numberOfSubdomains {inputs.cores};\nmethod scotch;\n"
        )
        self._write_text(os.path.join(system, "decomposeParDict"), decompose)

    def _write_outer_radius_stop(self, case_dir: str, inputs: CaseInputs2D) -> str:
        """Watchdog probe at the outer radius, or remove a stale 2D stop record."""
        stop_path = completion_path_2d(case_dir)
        if str(getattr(inputs, "stop_mode", "end_time") or "end_time") != RUN_MODE_TERMINATE:
            try:
                if os.path.isfile(stop_path):
                    os.remove(stop_path)
            except OSError:
                pass
            return ""
        points = terminate_probe_rake(
            float(inputs.radius),
            float(inputs.height),
            float(inputs.cell_size or 0.0),
            float(inputs.height_of_burst),
        )
        probe_r, probe_z, _probe_phi = terminate_probe_point(
            float(inputs.radius),
            float(inputs.height),
            float(inputs.cell_size or 0.0),
            float(inputs.height_of_burst),
        )
        requested = math.hypot(probe_r, probe_z)
        write_2d_wave_stop(
            case_dir,
            initial_completion_record(
                mode=RUN_MODE_TERMINATE,
                requested_stop_radius_m=requested,
                p_atm=float(inputs.p_atm),
                end_time_s=float(inputs.end_time_s),
            ),
        )
        locations = "\n".join(
            f"            ({x:.12g} {y:.12g} {z:.12g})" for x, y, z in points
        )
        return f"""
    watchdog2d
    {{
        type probes;
        libs ("libfieldFunctionObjects.so");
        fields (p);
        writeControl timeStep;
        writeInterval 1;
        probeLocations
        (
{locations}
        );
    }}
"""

    def _write_scripts_2d(self, case_dir: str, inputs: CaseInputs2D) -> None:
        self._write_text(os.path.join(case_dir, "check_alpha_c4.sh"), ALPHA_C4_CHECK_SCRIPT)
        init = self.initialization_command(inputs)
        solver = (
            f"mpirun -np {inputs.cores} blastFoam -parallel"
            if inputs.cores > 1
            else "blastFoam"
        )
        decompose = "decomposePar -force && " if inputs.cores > 1 else ""
        listed_fields = "p rho U T" if self._single_phase_ideal_gas(inputs) else "p rho U T alpha.c4"
        allrun = f"""#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
source "{self.openfoam_bashrc}" || true
set -eo pipefail
{init}
{decompose}{solver} 2>&1 | tee log.blastFoam
solver_rc=${{PIPESTATUS[0]}}
exit "$solver_rc"
"""
        if bool(getattr(inputs, "output_remap_data", False)):
            allrun += f"""
latest=$(ls -1d [0-9]* 0.[0-9]* 2>/dev/null | sort -g | tail -1)
{{
  echo '/* GGUI 2D remap snapshot ({REMAP_2D_FILENAME}) */'
  echo "time            ${{latest:-latest}};"
  echo 'sourceCase      ".";'
  echo 'fields          ({listed_fields});'
}} > {REMAP_2D_FILENAME}
"""
        allclean = f"""#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
rm -rf processor* [1-9]* 0.[0-9]* constant/polyMesh postProcessing dynamicCode 2>/dev/null || true
rm -f log.* *.foam {REMAP_2D_FILENAME} {COMPLETION_FILENAME_2D} 2>/dev/null || true
rm -rf 0 2>/dev/null || true
"""
        self._write_text(os.path.join(case_dir, "Allrun"), allrun)
        self._write_text(os.path.join(case_dir, "Allclean"), allclean)

    def _write_metadata(self, case_dir: str, inputs: CaseInputs2D, checked) -> None:
        hob = float(inputs.height_of_burst)
        remap = inputs.initialization_source != DIRECT_SOURCE
        remap_timing = None
        remap_region = None
        if remap:
            src_label = (
                inputs.mapping.specific_time
                if str(getattr(inputs.mapping, "time_mode", "") or "") == "specific"
                else ""
            )
            remap_timing = remap_timing_from_mapping(
                mapping_time=src_label or None,
                mapping_time_mode=getattr(inputs.mapping, "time_mode", None),
                target_time_label="0",
            )
            remap_region = remap_region_metadata(
                hob,
                mapped_radius=float(getattr(inputs.mapping, "mapped_radius", 0.0) or 0.0),
                source_time=src_label or str(getattr(inputs.mapping, "time_mode", "") or "latest"),
                time_mode=str(getattr(inputs.mapping, "time_mode", "") or ""),
                target_time="0",
            )
            user_r = float(getattr(inputs.mapping, "mapped_radius", 0.0) or 0.0)
            if user_r > 0.0:
                remap_region["copied_radius_m"] = user_r
                remap_region["requested_mapped_radius_m"] = user_r
            src_meta = read_handoff_metadata(str(inputs.mapping.case_path or "")) or {}
            src_extent = src_meta.get("field_r_max_m")
            if src_extent is None:
                from remap_snapshot_1d import read_snapshot_metadata

                snap_meta = read_snapshot_metadata(str(inputs.mapping.case_path or "")) or {}
                src_extent = snap_meta.get("field_r_max_m")
            if src_extent is not None:
                remap_region["source_field_r_max_m"] = float(src_extent)
            remap_region["physical_time_offset"] = remap_timing.physical_time_offset
            remap_region["source_physical_time"] = remap_timing.source_physical_time
            remap_region["target_initial_time"] = remap_timing.target_initial_time
            resolved = resolve_remap_source(str(inputs.mapping.case_path or ""))
            if resolved.ok:
                remap_region["remap_source_type"] = resolved.source_type
                if resolved.physical_time is not None:
                    remap_region["source_physical_time"] = resolved.physical_time
                    remap_timing = build_remap_timing(
                        source_time_label=f"{resolved.physical_time:.12g}",
                        target_time_label="0",
                    )
                    remap_region["physical_time_offset"] = remap_timing.physical_time_offset
                    remap_region["source_physical_time"] = remap_timing.source_physical_time
                    remap_region["target_initial_time"] = remap_timing.target_initial_time
        data: Dict[str, object] = {
            "dimension": "2D-axisymmetric",
            "coordinates": "r-z",
            "wedge_half_angle_deg": WEDGE_HALF_ANGLE_DEG,
            "mirrored_display_only": bool(inputs.mirrored_view),
            "domain": checked.domain.to_metadata(),
            "initialization_source": inputs.initialization_source,
            "height_of_burst_m": hob,
            "charge_center": list(charge_center_xyz(hob)),
            "hob_source": HOB_SOURCE_USER_TARGET,
            "mesh_mode": inputs.mesh_mode,
            "startup_seed": checked.seed_plan.to_dict() if checked.seed_plan else None,
            "runtime_amr_max_refinement": (
                inputs.dyn_refine_max if inputs.mesh_mode == DYNAMIC_MESH else None
            ),
            "mapping": asdict(inputs.mapping),
            "remap_region": remap_region,
            "remap_timing": None if remap_timing is None else remap_timing.as_dict(),
            "warnings": list(checked.warnings),
        }
        if remap:
            src_handoff = read_handoff_metadata(str(inputs.mapping.case_path or ""))
            if src_handoff is None:
                resolved_src = resolve_remap_source(str(inputs.mapping.case_path or ""))
                meta = resolved_src.metadata if resolved_src is not None else None
                if isinstance(meta, dict) and meta.get("handoff_radius_m") is not None:
                    src_handoff = {
                        "remap_radius_m": meta.get("remap_radius_m"),
                        "dr_1d_m": meta.get("dr_1d_m"),
                        "remap_front_buffer_cells": meta.get("remap_front_buffer_cells"),
                        "handoff_radius_m": meta.get("handoff_radius_m"),
                        "handoff_time_s": meta.get("handoff_time_s")
                        or meta.get("arrival_time_s")
                        or meta.get("source_physical_time"),
                        "source_1d_case": meta.get("source_1d_case")
                        or meta.get("source_case_path"),
                        "field_r_max_m": meta.get("field_r_max_m"),
                    }
            if src_handoff:
                merged = merge_target_handoff(
                    src_handoff,
                    target_2d_case=canonical_case_path(case_dir),
                    hob_m=hob,
                    charge_center=list(charge_center_xyz(hob)),
                    actual_remap_geometry=remap_region,
                )
                write_handoff_metadata(case_dir, merged)
                data["remap_handoff"] = merged
        self._write_text(
            os.path.join(case_dir, "case_2d.json"),
            json.dumps(data, indent=2, sort_keys=True) + "\n",
        )
        if inputs.energy_j_per_kg is not None and inputs.rho_charge is not None:
            jwl_act.write_jwl_energy_audit(
                case_dir,
                jwl_act.v2_activation(
                    float(inputs.energy_j_per_kg),
                    float(inputs.rho_charge),
                    material_name=str(inputs.material_name or ""),
                    dimension="2D",
                ),
                mass_kg=None if inputs.mass_kg is None else float(inputs.mass_kg),
            )
