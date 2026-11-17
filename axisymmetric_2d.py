"""Pure validation and derived calculations for axisymmetric 2D cases."""
from __future__ import annotations

import math
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, Optional, Tuple

from charge_seed_plan import ChargeSeedPlan, build_charge_seed_plan
from models import SourceModelError, is_ideal_gas_source, normalize_source_model
from models_2d import CaseInputs2D
from physical_charge_geometry import PhysicalChargeGeometry, physical_charge_geometry


DIRECT_SOURCE = "Direct Charge"
REMAP_SOURCE = "From 1D"
FIXED_MESH = "Fixed Mesh"
DYNAMIC_MESH = "Dynamic Mesh (AMR)"
BOUNDARY_OPEN = "Open"
BOUNDARY_SLIP = "Reflecting slip wall"
REQUIRED_FIELDS = ("p", "T", "U", "rho.air", "rho.c4", "alpha.c4")


@dataclass(frozen=True)
class AxisymmetricDomain:
    requested_radius: float
    requested_height: float
    effective_radius: float
    effective_height: float
    cell_size: float
    radial_cells: int
    vertical_cells: int
    adjusted: bool

    @property
    def total_cells(self) -> int:
        """Computational wedge cells; display mirroring never changes this value."""
        return self.radial_cells * self.vertical_cells

    def to_metadata(self) -> Dict[str, Any]:
        return asdict(self) | {"total_computational_cells": self.total_cells}


@dataclass(frozen=True)
class ValidationResult2D:
    domain: Optional[AxisymmetricDomain]
    charge: Optional[PhysicalChargeGeometry]
    seed_plan: Optional[ChargeSeedPlan]
    errors: Tuple[str, ...] = field(default_factory=tuple)
    warnings: Tuple[str, ...] = field(default_factory=tuple)

    @property
    def valid(self) -> bool:
        return not self.errors

    def require_valid(self) -> "ValidationResult2D":
        if self.errors:
            raise ValueError("\n".join(self.errors))
        return self


@dataclass(frozen=True)
class MappingValidationReport:
    valid: bool
    source_case: str
    source_time: str
    target_cell_count: int
    mapped_radius: float
    mapped_fields: Tuple[str, ...]
    missing_fields: Tuple[str, ...]
    warnings: Tuple[str, ...]
    errors: Tuple[str, ...]
    source_cell_count: Optional[int] = None
    source_resolution: Optional[float] = None
    target_resolution: Optional[float] = None
    mass_before: Optional[float] = None
    mass_after: Optional[float] = None
    energy_before: Optional[float] = None
    energy_after: Optional[float] = None
    conservation_verified: bool = False

    remap_source_type: str = ""
    source_physical_time: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["method"] = (
            "radial interpolation of the 1D spherical profile about the target "
            "charge centre [0, HOB, 0]; ambient outside the 1D extent; "
            "no below-ground mirror"
        )
        data["conservative"] = False
        data["conservation_note"] = (
            "Mass and energy are not reported unless an independently verified "
            "integration definition is available."
        )
        return data


def direct_sphere_selected_volume_m3(
    domain: AxisymmetricDomain,
    *,
    centre_height_m: float,
    radius_m: float,
    half_angle_deg: float = 5.0,
) -> Tuple[int, float]:
    """Full-revolution volume of wedge cells whose centre lies in the sphere.

    The centre is the centroid of the straight-edged annular trapezoid written
    by blockMesh, which is the difference of two similar triangles. OpenFOAM
    ``writeCellCentres`` on a 15 mm wedge matched this radius to 1e-8 m.
    The returned volume is the selected wedge volume times a full revolution.
    """
    dx = float(domain.cell_size)
    nr = int(domain.radial_cells)
    nz = int(domain.vertical_cells)
    radius = float(radius_m)
    hob = float(centre_height_m)
    angle = math.radians(float(half_angle_deg))
    cos_angle = math.cos(angle)
    tol = 1.0e-12
    count = 0
    volume = 0.0
    for i in range(nr):
        inner = i * dx
        outer = (i + 1) * dx
        radial = (2.0 * cos_angle / 3.0) * (
            (outer**3 - inner**3) / (outer**2 - inner**2)
        )
        if radial > radius + tol:
            break
        # Straight wedge edges, then scale the wedge up to a full revolution.
        # A circular shell pi*(r1^2-r0^2)*dy is slightly larger than that hex.
        shell = (
            (outer**2 - inner**2)
            * math.sin(angle)
            * cos_angle
            * dx
            * math.pi
            / angle
        )
        remaining_sq = radius * radius - radial * radial
        if remaining_sq < -tol:
            continue
        half_height = math.sqrt(max(0.0, remaining_sq))
        low = max(0, math.ceil((hob - half_height) / dx - 0.5 - tol))
        high = min(nz - 1, math.floor((hob + half_height) / dx - 0.5 + tol))
        if high < low:
            continue
        n_here = high - low + 1
        count += n_here
        volume += n_here * shell
    return count, volume


def direct_selected_volume_m3(
    domain: AxisymmetricDomain,
    centre_height_m: float,
    shape: str,
    radius_m: float,
    length_m: float = 0.0,
    half_angle_deg: float = 5.0,
) -> tuple[int, float]:
    """Full-revolution volume of base-mesh cells whose centres lie in the charge.

    Sphere and cylinder use the same OpenFOAM centre test as ``setFields``.
    The returned volume is what a uniform density is integrated over.
    """
    if shape in ("Sphere", "Hemisphere"):
        return direct_sphere_selected_volume_m3(
            domain,
            centre_height_m=centre_height_m,
            radius_m=radius_m,
            half_angle_deg=half_angle_deg,
        )
    dx = float(domain.cell_size)
    radial_cells = int(domain.radial_cells)
    height_cells = int(domain.vertical_cells)
    half = math.radians(float(half_angle_deg))
    cos_half = math.cos(half)
    sin_half = math.sin(half)
    radius_limit = float(radius_m)
    half_length = 0.5 * float(length_m)
    centre = float(centre_height_m)
    tol = 1.0e-12
    count = 0
    volume = 0.0
    for i in range(radial_cells):
        r0 = i * dx
        r1 = (i + 1) * dx
        radial = (
            (2.0 * cos_half / 3.0) * ((r1**3 - r0**3) / (r1**2 - r0**2))
        )
        shell = (r1**2 - r0**2) * sin_half * cos_half * dx * math.pi / half
        for j in range(height_cells):
            y_centre = (j + 0.5) * dx
            if (
                radial <= radius_limit + tol
                and centre - half_length - tol
                <= y_centre
                <= centre + half_length + tol
            ):
                count += 1
                volume += shell
    return count, volume


def initialization_charge_notice(
    *,
    source: str,
    method: str,
    mesh_mode: str,
    nominal_density: float,
    requested_mass: float,
    selected_cells: int,
    selected_volume_m3: float,
    seed_level: int = 0,
    startup_refinement: bool = False,
) -> str:
    """State requested and initialized charge quantities with no acceptance cutoff.

    Nominal density is the material value the user entered. It is not replaced
    by the density written into the initial field.
    """
    if source != DIRECT_SOURCE:
        return ""
    if selected_cells <= 0 or selected_volume_m3 <= 0.0:
        # The base-mesh centre count is not the initialized charge when the
        # initialization plan will refine before selecting cells.
        if startup_refinement:
            return ""
        return (
            "No cell centre lies inside the requested charge. "
            "Initialization will not place it."
        )
    nominal = float(nominal_density)
    requested = float(requested_mass)
    whole_mass = nominal * float(selected_volume_m3)
    discrepancy = 100.0 * (whole_mass / requested - 1.0) if requested else 0.0
    if mesh_mode == DYNAMIC_MESH and int(seed_level) > 0 and method != "Ideal-Gas":
        return (
            f"Charge density stays {nominal:.4g} kg/m³. "
            f"Requested mass is {requested:.4g} kg. "
            f"The base mesh alone would represent {whole_mass:.4g} kg "
            f"({discrepancy:+.2f}%) in {selected_cells} cells. "
            "That figure is a centre count on the unrefined mesh, sector volume times 36. "
            "Startup refinement replaces that selection. "
            "The represented mass is measured from the initialized fields."
        )
    return (
        f"Charge density stays {nominal:.4g} kg/m³. "
        f"Requested mass is {requested:.4g} kg. "
        f"Whole-cell initialization represents {whole_mass:.4g} kg "
        f"({discrepancy:+.2f}%) in {selected_cells} cells. "
        "That full-charge figure is the mesh-sector volume times 36."
    )


def align_axisymmetric_domain(radius: float, height: float, cell_size: float) -> AxisymmetricDomain:
    """Align domain to integer cells without shrinking below the request.

    User-entered radius and height are minimum requested dimensions. Domain size
    affects wave propagation and boundary-reflection timing, so reducing either
    dimension below the request is not acceptable. Cell counts therefore use
    ``math.ceil(requested / cell_size)`` rather than rounding to nearest.
    """
    r = float(radius)
    h = float(height)
    dx = float(cell_size)
    if not all(math.isfinite(v) for v in (r, h, dx)) or min(r, h, dx) <= 0:
        raise ValueError("Radius, Height and Base Cell Size must be finite and > 0.")
    nr = max(1, int(math.ceil(r / dx - 1e-15)))
    nz = max(1, int(math.ceil(h / dx - 1e-15)))
    er = nr * dx
    eh = nz * dx
    tol_r = 1e-9 * max(1.0, r)
    tol_h = 1e-9 * max(1.0, h)
    return AxisymmetricDomain(
        requested_radius=r,
        requested_height=h,
        effective_radius=er,
        effective_height=eh,
        cell_size=dx,
        radial_cells=nr,
        vertical_cells=nz,
        adjusted=abs(er - r) > tol_r or abs(eh - h) > tol_h,
    )


def _charge_fits(inputs: CaseInputs2D, domain: AxisymmetricDomain, charge: PhysicalChargeGeometry) -> bool:
    zc = float(inputs.height_of_burst)
    if charge.shape in ("Sphere", "Hemisphere"):
        radial = charge.radius_m
        half_height = charge.radius_m
    else:
        radial = charge.cylinder_radius_m
        half_height = 0.5 * charge.length_m
    if radial > domain.effective_radius + 1e-12:
        return False
    if zc + half_height > domain.effective_height + 1e-12:
        return False
    # A Sphere may be centred on a reflecting bottom (HOB=0). Its radius still
    # comes from the full-sphere volume, and the domain holds the upper half.
    # A Hemisphere uses the hemisphere volume and the same ground placement.
    # Do not require zc - r >= 0 in either ground case.
    if zc - half_height >= -1e-12:
        return True
    return (
        charge.shape in ("Sphere", "Hemisphere")
        and inputs.bottom_boundary == BOUNDARY_SLIP
        and abs(zc) <= 1e-12
        and abs(float(inputs.charge_center_r)) <= 1e-12
    )


def validate_case_inputs_2d(inputs: CaseInputs2D) -> ValidationResult2D:
    errors = []
    warnings = []
    domain = None
    charge = None
    seed_plan = None

    if inputs.cell_size is None:
        errors.append("Base Cell Size is undefined.")
    else:
        try:
            domain = align_axisymmetric_domain(inputs.radius, inputs.height, inputs.cell_size)
            if domain.adjusted:
                warnings.append(
                    "Effective domain was aligned to the requested Base Cell Size: "
                    f"R={domain.effective_radius:.6g} m, H={domain.effective_height:.6g} m "
                    f"({domain.radial_cells}×{domain.vertical_cells} cells)."
                )
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))

    if inputs.initialization_source not in (DIRECT_SOURCE, REMAP_SOURCE):
        errors.append("Initialization Source must be Direct Charge or From 1D.")
    if inputs.mesh_mode not in (FIXED_MESH, DYNAMIC_MESH):
        errors.append("Mesh Mode must be Fixed Mesh or Dynamic Mesh (AMR).")
    if abs(float(inputs.charge_center_r)) > 1e-12:
        errors.append("Axisymmetric charge centre Radius r is locked to 0.")
    if abs(float(inputs.detonation_radius)) > 1e-12:
        errors.append("Axisymmetric detonation Radius r is locked to 0.")
    if inputs.charge_shape not in ("Sphere", "Hemisphere", "Cylinder"):
        errors.append(
            "Axisymmetric Direct Charge supports Sphere, Hemisphere, or axial Cylinder."
        )
    if inputs.charge_shape == "Hemisphere":
        if abs(float(inputs.height_of_burst)) > 1e-12:
            errors.append(
                "Hemisphere rests on the ground. Set the charge-centre height to 0. "
                "A Sphere is unchanged."
            )
        if inputs.bottom_boundary != BOUNDARY_SLIP:
            errors.append(
                "Hemisphere requires a reflecting ground. "
                "The bottom boundary must be Reflecting slip wall."
            )
    for name, preset in (
        ("Outer Radius", inputs.outer_boundary),
        ("Top", inputs.top_boundary),
        ("Ground / Bottom", inputs.bottom_boundary),
    ):
        if preset not in (BOUNDARY_OPEN, BOUNDARY_SLIP):
            errors.append(f"{name} boundary must be Open or Reflecting slip wall.")
    if inputs.refine_indicator_field != "densityGradient":
        errors.append("Only the validated densityGradient runtime AMR estimator is supported.")
    if inputs.cores < 1:
        errors.append("Processor cores must be at least 1.")
    if inputs.max_co <= 0 or inputs.end_time_s <= 0 or inputs.delta_t <= 0:
        errors.append("maxCo, End Time and initial time step must be > 0.")

    if inputs.initialization_source == DIRECT_SOURCE:
        try:
            charge = physical_charge_geometry(inputs)
            if domain is not None and not _charge_fits(inputs, domain, charge):
                errors.append("The complete on-axis charge must fit inside the effective 2D domain.")
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))

        direct_ig = False
        try:
            normalize_source_model(getattr(inputs, "source_model", None))
            direct_ig = is_ideal_gas_source(getattr(inputs, "source_model", None))
        except SourceModelError as exc:
            errors.append(str(exc))
        if direct_ig and inputs.charge_shape not in ("Sphere", "Hemisphere", "Cylinder"):
            errors.append("Direct Ideal-Gas supports Sphere, Hemisphere, or axial Cylinder.")
        if inputs.mesh_mode == DYNAMIC_MESH and not direct_ig:
            try:
                seed_plan = build_charge_seed_plan(inputs)
                if not seed_plan.is_safe:
                    errors.append(seed_plan.reason)
                warnings.extend(seed_plan.warnings)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        elif charge is not None:
            cells = charge.d_min_m / max(float(inputs.cell_size), 1e-12)
            if cells + 1e-9 < float(inputs.charge_seed_min_cells):
                mesh_name = "Ideal-Gas burst" if direct_ig else "Fixed Mesh"
                errors.append(
                    f"{mesh_name} cannot resolve the charge at the requested Base Cell Size "
                    f"({cells:.2f} cells across {charge.d_min_name}; minimum "
                    f"{inputs.charge_seed_min_cells}). Reduce Base Cell Size."
                )
    else:
        source = inputs.mapping
        if not (source.case_path or "").strip():
            errors.append("From 1D requires a source case.")
        if source.time_mode not in ("latest", "specific"):
            errors.append("Source time mode must be latest or specific.")
        if source.time_mode == "specific" and not (source.specific_time or "").strip():
            errors.append("A specific source time is required.")
        from remap_extent import (
            CLARIFY_SOURCE_DOMAIN,
            configured_domain_radius_1d,
            destination_2d_coverage_error,
        )

        extent = configured_domain_radius_1d(source.case_path)
        transfer_r = extent.radius_m
        if transfer_r is None or float(transfer_r) <= 0:
            errors.append(extent.message or CLARIFY_SOURCE_DOMAIN)
        elif domain is not None:
            cover = destination_2d_coverage_error(
                domain_radius_m=float(domain.effective_radius),
                domain_height_m=float(domain.effective_height),
                hob_m=float(inputs.height_of_burst),
                source_radius_m=float(transfer_r),
            )
            if cover:
                errors.append(cover)

    for probe in inputs.probes:
        if probe.radius < 0 or probe.height < 0:
            errors.append(f"Probe {probe.name!r} coordinates must be non-negative.")
        elif domain and (
            probe.radius > domain.effective_radius or probe.height > domain.effective_height
        ):
            errors.append(f"Probe {probe.name!r} lies outside the computational domain.")

    return ValidationResult2D(
        domain=domain,
        charge=charge,
        seed_plan=seed_plan,
        errors=tuple(dict.fromkeys(errors)),
        warnings=tuple(dict.fromkeys(warnings)),
    )


def resolve_source_time(case_path: str, time_mode: str, specific_time: str = "") -> Optional[str]:
    if time_mode == "specific":
        return specific_time.strip() or None
    values = []
    try:
        entries = os.listdir(case_path)
    except OSError:
        return None
    for entry in entries:
        try:
            value = float(entry)
        except ValueError:
            continue
        if value >= 0 and os.path.isdir(os.path.join(case_path, entry)):
            values.append((value, entry))
    return max(values, default=(None, None))[1]


def validate_mapping_source(
    inputs: CaseInputs2D,
    *,
    required_fields: Iterable[str] = REQUIRED_FIELDS,
) -> MappingValidationReport:
    result = validate_case_inputs_2d(inputs)
    source = inputs.mapping
    source_case = os.path.abspath(source.case_path) if source.case_path else ""
    source_time = resolve_source_time(source_case, source.time_mode, source.specific_time)
    errors = list(result.errors)
    warnings = list(result.warnings)
    mapped = []
    missing = []
    remap_source_type = ""
    source_physical_time = None
    snapshot_ok = False
    remap_blocked = False
    if not os.path.isdir(source_case):
        errors.append("The selected 1D source case does not exist.")
    else:
        from case_topology import CaseDimension, classify_case_topology
        from remap_snapshot_1d import SOURCE_SNAPSHOT, resolve_remap_source

        classification = classify_case_topology(source_case)
        if classification.classification != CaseDimension.AXISYMMETRIC_WEDGE:
            errors.append(
                "The source case is not verified as an axisymmetric wedge "
                f"({classification.classification.value}: {classification.reason})."
            )
        resolved = resolve_remap_source(source_case)
        remap_source_type = resolved.source_type
        source_physical_time = resolved.physical_time
        if resolved.blocked:
            errors.append(resolved.message)
            remap_blocked = True
        elif resolved.ok and resolved.source_type == SOURCE_SNAPSHOT:
            source_time = resolved.time_label
            mapped = list(resolved.field_names) or ["p", "T", "U"]
            missing = []
            snapshot_ok = True
            warnings.append(resolved.message)
        elif resolved.ok:
            source_time = resolved.time_label or source_time
            warnings.append(resolved.message)
        else:
            errors.append(resolved.message)
        from models import SOURCE_MODEL_IG
        from remap_snapshot_1d import positive_source_model

        identified = positive_source_model(source_case)
        ig_source = identified == SOURCE_MODEL_IG
        if identified == "conflict":
            errors.append(
                "Conflicting remap source model evidence; Ideal-Gas and JWL cannot be mixed."
            )
        phase_path = os.path.join(source_case, "constant", "phaseProperties")
        try:
            with open(phase_path, "r", encoding="utf-8", errors="ignore") as stream:
                phase_text = stream.read()
            if ig_source:
                if "idealGas" not in phase_text or re.search(r"\bphases\s*\(", phase_text):
                    errors.append(
                        "Source material/EOS is not a single-phase Ideal-Gas case."
                    )
            else:
                if "JWL" not in phase_text or "phases" not in phase_text:
                    errors.append("Source material/EOS is not compatible with the target JWL case.")
                rho_tokens = (
                    f"rho0 {inputs.rho_charge:g}",
                    f"rho0 {inputs.rho_charge:.1f}",
                )
                if not any(token in phase_text for token in rho_tokens):
                    warnings.append(
                        "Source explosive density could not be matched exactly to the target; "
                        "review phaseProperties before mapping."
                    )
        except OSError:
            errors.append("Source constant/phaseProperties is missing.")
        if ig_source:
            required_fields = ("p", "T", "U", "rho")
    if snapshot_ok or remap_blocked:
        pass
    elif not source_time:
        errors.append("The selected source time does not exist.")
    else:
        tdir = os.path.join(source_case, source_time)
        if not os.path.isdir(tdir):
            errors.append(f"Source time {source_time!r} does not exist.")
        else:
            for name in required_fields:
                if os.path.isfile(os.path.join(tdir, name)):
                    mapped.append(name)
                else:
                    missing.append(name)
            if missing:
                errors.append("Required source fields are missing: " + ", ".join(missing))
    from remap_extent import configured_domain_radius_1d, transfer_limit_notes

    extent = configured_domain_radius_1d(source_case)
    transfer_r = float(extent.radius_m) if extent.ok and extent.radius_m else 0.0
    warnings.extend(transfer_limit_notes(source_case))
    warnings.append(
        "Radial mapping about the target charge centre [0, HOB, 0] is not conservative."
    )
    domain = result.domain
    return MappingValidationReport(
        valid=not errors,
        source_case=source_case,
        source_time=source_time or "",
        target_cell_count=domain.total_cells if domain else 0,
        mapped_radius=transfer_r,
        mapped_fields=tuple(mapped),
        missing_fields=tuple(missing),
        warnings=tuple(dict.fromkeys(warnings)),
        errors=tuple(dict.fromkeys(errors)),
        source_resolution=source.source_resolution,
        target_resolution=inputs.cell_size,
        remap_source_type=remap_source_type,
        source_physical_time=source_physical_time,
    )
