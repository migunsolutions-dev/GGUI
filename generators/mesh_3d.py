"""Snappy, obstacles, blockMesh, relief, and outer-band helpers."""

import os
import shutil
from typing import Dict, Optional, Tuple
try:
    import pyvista as pv
except ImportError:
    pv = None
from charge_seed_plan import build_charge_seed_plan
from initialization_plan import effective_dyn_refine_enabled, outer_band_effective_level, outer_band_level_string
from models import CaseInputs3D

class Mesh3DMixin:
    def _write_change_dictionary(self, case_dir: str):
        content = self._foam_header("changeDictionaryDict", "dictionary", "system")
        # OF9: after addEmptyPatch, 0/ must have boundaryField for ALL patches including internalPatch.
        # Patch type "internal" (addEmptyPatch) requires patchField type "internal", not "calculated".
        content += """
U { boundaryField { internalPatch { type internal; } "obs.*" { type fixedValue; value uniform (0 0 0); } } }
T { boundaryField { internalPatch { type internal; } "obs.*" { type zeroGradient; } } }
p { boundaryField { internalPatch { type internal; } "obs.*" { type zeroGradient; } } }
"alpha.c4" { boundaryField { internalPatch { type internal; } "obs.*" { type zeroGradient; } } }
"rho.c4" { boundaryField { internalPatch { type internal; } "obs.*" { type zeroGradient; } } }
"rho.air" { boundaryField { internalPatch { type internal; } "obs.*" { type zeroGradient; } } }
"""
        self._write_text(os.path.join(case_dir, "system", "changeDictionaryDict"), content)


    def _write_surface_features_dict(self, case_dir: str, stl_names: list, inputs=None):
        # Filename MUST be surfaceFeaturesDict (pipeline calls surfaceFeatures without -dict). FoamFile object for OF9 compatibility.
        content = self._foam_header("surfaceFeatureExtractDict", "dictionary", "system")
        content += "\nsurfaces\n(\n"
        for name in stl_names:
            content += f'    "{name}"\n'
        content += ");\n\n"
        inc_angle = getattr(inputs, "mesh_included_angle", None) or getattr(inputs, "obstacle_feature_angle", 120) if inputs else 120
        content += f"includedAngle   {inc_angle};\n\n"
        content += "subsetFeatures\n{\n    nonManifoldEdges yes;\n    openEdges yes;\n}\n"
        self._write_text(os.path.join(case_dir, "system", "surfaceFeaturesDict"), content)


    def _snappy_charge_pre_level(self, inputs: CaseInputs3D, dims: Optional[Dict[str, float]] = None) -> int:
        """Return snappy inside pre-level for charge geometry.

        We keep this at 0 so inner charge refinement is handled only by explicit
        topoSet/refineMesh stages. This avoids mixed inside levels caused by combining
        snappy inside refinement with capture/charge loops.
        """
        return 0


    def _snappy_charge_geometry_block(self, inputs: CaseInputs3D, dims: Dict[str, float]) -> str:
        """Return a snappy geometry sub-block (geometry{} section) for the charge refinement
        region, named 'chargeRegionSnappy'.  Used by refinementRegions pre-refinement.

        Uses the TRUE charge geometry (no envelope inflation).  Capturability on the base mesh
        must be validated by _is_charge_capturable_on_base_mesh() before calling this.
        """
        shape = getattr(inputs, "charge_shape", "Sphere")
        cx, cy, cz = inputs.charge_center
        if shape == "Sphere":
            r = float(dims.get("radius", 0.05))
            return (f"    chargeRegionSnappy\n    {{\n"
                    f"        type searchableSphere;\n"
                    f"        centre ({cx:.6g} {cy:.6g} {cz:.6g});\n"
                    f"        radius {r:.6g};\n"
                    f"    }}\n")
        if shape == "Cylinder":
            r = float(dims.get("radius", 0.05))
            length = float(dims.get("length", 0.1))
            half_l = length / 2.0
            p1 = [cx, cy, cz]
            p2 = [cx, cy, cz]
            idx = {"X": 0, "Y": 1, "Z": 2}.get(getattr(inputs, "cylinder_axis", "Z"), 2)
            p1[idx] -= half_l
            p2[idx] += half_l
            return (f"    chargeRegionSnappy\n    {{\n"
                    f"        type searchableCylinder;\n"
                    f"        point1 ({p1[0]:.6g} {p1[1]:.6g} {p1[2]:.6g});\n"
                    f"        point2 ({p2[0]:.6g} {p2[1]:.6g} {p2[2]:.6g});\n"
                    f"        radius {r:.6g};\n"
                    f"    }}\n")
        if shape == "Cuboid":
            if "length" in dims and "width" in dims and "height" in dims:
                hx = dims["length"] / 2.0
                hy = dims["width"] / 2.0
                hz = dims["height"] / 2.0
            else:
                side = dims.get("side", 0.1)
                hx = hy = hz = side / 2.0
            return (f"    chargeRegionSnappy\n    {{\n"
                    f"        type searchableBox;\n"
                    f"        min ({cx-hx:.6g} {cy-hy:.6g} {cz-hz:.6g});\n"
                    f"        max ({cx+hx:.6g} {cy+hy:.6g} {cz+hz:.6g});\n"
                    f"    }}\n")
        # Fallback: sphere with true radius
        r = float(dims.get("radius", 0.05))
        return (f"    chargeRegionSnappy\n    {{\n"
                f"        type searchableSphere;\n"
                f"        centre ({cx:.6g} {cy:.6g} {cz:.6g});\n"
                f"        radius {r:.6g};\n"
                f"    }}\n")


    def _assert_outer_roundtrip_supported(self, inputs: CaseInputs3D) -> None:
        """Block regeneration that would silently alter imported outer semantics."""
        if not effective_dyn_refine_enabled(inputs):
            return
        if getattr(inputs, "charge_outer_refine_enable", False) is False:
            return
        mode = str(getattr(inputs, "charge_outer_mode", None) or "inside").strip().lower()
        if mode not in ("inside", "distance"):
            raise ValueError(
                f"Unsupported chargeRefineOuter mode {mode!r}. "
                "Regeneration is blocked to avoid silent conversion to mode inside. "
                "Preserve the OpenFOAM dictionaries or clear Outer settings deliberately."
            )
        if mode == "distance":
            pairs = getattr(inputs, "charge_outer_distance_levels", None) or []
            if not pairs:
                raise ValueError(
                    "Imported chargeRefineOuter mode distance has no (distance, level) "
                    "pairs; regeneration is blocked."
                )


    def _charge_outer_refine_levels(self, inputs: CaseInputs3D) -> tuple:
        """Return (add_charge_outer: bool, level_str: Optional[str]).

        Computes outer transition refinement levels independently of the inner (Inside) setting.
        When Inside > 0, both chargeRegionSnappy (inner) and chargeRefineOuter (outer) can
        coexist in snappy refinementRegions — snappy takes the per-cell maximum, so the inner
        region reaches inside_level and the surrounding band reaches outer_max.
        Fixed Mesh: no charge outer refinement.

        Dyn Mesh gating matches initialization_plan.effective_dyn_refine_enabled /
        outer_band_level_string (shared with the capture guard).
        """
        mode = str(getattr(inputs, "charge_outer_mode", None) or "inside").lower()
        dist_pairs = getattr(inputs, "charge_outer_distance_levels", None)
        if mode == "distance" and dist_pairs:
            # Lossless re-emit of distance pairs (never convert to inside).
            if not effective_dyn_refine_enabled(inputs):
                return False, None
            if getattr(inputs, "charge_outer_refine_enable", False) is False:
                return False, None
            return True, "distance"
        level_str = outer_band_level_string(inputs)
        if level_str is None:
            return False, None
        return True, level_str


    def _charge_outer_refinement_region_line(self, inputs: CaseInputs3D, level_str: str) -> str:
        """Emit chargeRefineOuter refinementRegions entry (inside or distance)."""
        mode = str(getattr(inputs, "charge_outer_mode", None) or "inside").lower()
        dist_pairs = getattr(inputs, "charge_outer_distance_levels", None)
        if mode == "distance" and dist_pairs:
            parts = []
            for a, b in dist_pairs:
                parts.append(f"({a:g} {int(b)})")
            inner = " ".join(parts)
            return (
                f"        chargeRefineOuter {{ mode distance; levels ({inner}); }}\n"
            )
        try:
            outer_lv = int(str(level_str).strip().split()[0])
        except ValueError:
            outer_lv = 0
        if outer_lv <= 0:
            return ""
        return (
            f"        chargeRefineOuter {{ mode inside; levels ((1e15 {outer_lv})); }}\n"
        )


    def _characteristic_charge_extent_m(self, inputs: CaseInputs3D, dims: Dict[str, float]) -> float:
        """Single length scale for legacy auto outside_extent (shell beyond charge)."""
        shape = getattr(inputs, "charge_shape", "Sphere")
        if shape == "Cuboid":
            if "length" in dims and "width" in dims and "height" in dims:
                hx = float(dims["length"]) / 2.0
                hy = float(dims["width"]) / 2.0
                hz = float(dims["height"]) / 2.0
            else:
                s = float(dims.get("side", 0.1)) / 2.0
                hx = hy = hz = s
            return max(hx, hy, hz)
        if shape == "Cylinder":
            r = float(dims.get("radius", 0.05))
            half_l = float(dims.get("length", 0.1)) / 2.0
            return max(r, half_l)
        return float(dims.get("radius", 0.05))


    def _resolve_transition_outside_extent_m(
        self, inputs: CaseInputs3D, dims: Dict[str, float], cell_size: float,
    ) -> Tuple[float, bool, str]:
        """Physical shell thickness beyond the charge surface for the transition region.

        Explicit ``outside_extent`` wins over ``bubble_radius_factor`` auto policy.
        Auto extent uses bubble_radius_factor only: extent = R_char*(factor-1).
        ``transition_cells`` does not enlarge the shell in metres (it still sets
        nCellsBetweenLevels elsewhere).
        """
        _ = cell_size  # retained for call-site compatibility; not used for auto extent
        r_char = self._characteristic_charge_extent_m(inputs, dims)
        oe_raw = getattr(inputs, "outside_extent", None)
        if oe_raw is not None:
            try:
                v = float(oe_raw)
                if v > 0.0:
                    return v, False, f"user outside_extent = {v:.6g} m (physical shell beyond charge)"
            except (TypeError, ValueError):
                pass
        factor = max(0.5, min(5.0, getattr(inputs, "bubble_radius_factor", 1.5)))
        extent = max(0.0, r_char * (factor - 1.0))
        desc = (
            f"auto: R_char≈{r_char:.6g} m, bubble_radius_factor={factor:.3g} "
            f"⇒ outside_extent≈{extent:.6g} m (bubble_radius_factor only; "
            f"transition_cells does not enlarge shell geometry)"
        )
        return extent, True, desc


    def _charge_refine_outer_snappy_geometry_entry(self, inputs: CaseInputs3D, dims: Dict[str, float]) -> str:
        """One geometry{} entry for chargeRefineOuter, matching charge shape (not charge capture).

        When ``charge_outer_geometry`` is present (imported OpenFOAM case), re-emit it
        unchanged. Never silently rebuild an arbitrary imported solid from one
        ``outside_extent`` scalar.
        """
        imported = getattr(inputs, "charge_outer_geometry", None)
        if isinstance(imported, dict) and imported.get("type"):
            from physical_charge_geometry import format_searchable_outer_geometry

            entry = format_searchable_outer_geometry(imported)
            self._last_transition_region_meta = {
                "outside_extent_m": getattr(inputs, "outside_extent", None),
                "outside_extent_auto": False,
                "policy_description": "re-emitted imported chargeRefineOuter geometry (lossless)",
                "charge_shape": getattr(inputs, "charge_shape", "Sphere"),
                "extent_source": "imported_charge_outer_geometry",
                "charge_capture_radius_not_used_for_transition": True,
                "snappy_type": imported.get("type"),
                "imported_geometry": True,
            }
            return entry

        cell_size = max(1e-9, float(getattr(inputs, "cell_size", 0.1)))
        extent_m, is_auto, desc = self._resolve_transition_outside_extent_m(inputs, dims, cell_size)
        self._last_transition_region_meta = {
            "outside_extent_m": extent_m,
            "outside_extent_auto": is_auto,
            "policy_description": desc,
            "charge_shape": getattr(inputs, "charge_shape", "Sphere"),
            "extent_source": "bubble_radius_factor_auto" if is_auto else "user_outside_extent",
            "charge_capture_radius_not_used_for_transition": True,
            "imported_geometry": False,
        }
        shape = getattr(inputs, "charge_shape", "Sphere")
        cx, cy, cz = inputs.charge_center
        if shape == "Sphere":
            r = float(dims.get("radius", 0.05))
            outer_r = r + extent_m
            self._last_transition_region_meta["transition_shape"] = "sphere"
            self._last_transition_region_meta["physical_charge_radius_m"] = r
            self._last_transition_region_meta["effective_outer_radius_m"] = outer_r
            self._last_transition_region_meta["snappy_type"] = "searchableSphere"
            self._last_transition_region_meta["outer_radius_m"] = outer_r
            return (
                f"    chargeRefineOuter {{ type searchableSphere; centre ({cx:.6g} {cy:.6g} {cz:.6g}); "
                f"radius {outer_r:.6g}; }}\n"
            )
        if shape == "Hemisphere":
            from physical_charge_geometry import hemisphere_ground_face

            radius = float(dims.get("radius", 0.05))
            _face, normal = hemisphere_ground_face(inputs)
            centre = (cx, cy, cz)
            box_min = [cx, cy, cz]
            box_max = [cx, cy, cz]
            for axis, component in enumerate(normal):
                if component > 0.5:
                    box_max[axis] = centre[axis] + radius + extent_m
                elif component < -0.5:
                    box_min[axis] = centre[axis] - radius - extent_m
                else:
                    box_min[axis] = centre[axis] - radius - extent_m
                    box_max[axis] = centre[axis] + radius + extent_m
            self._last_transition_region_meta["transition_shape"] = "hemisphere_box"
            self._last_transition_region_meta["ground_normal"] = list(normal)
            self._last_transition_region_meta["physical_charge_radius_m"] = radius
            self._last_transition_region_meta["snappy_type"] = "searchableBox"
            self._last_transition_region_meta["box_min"] = box_min
            self._last_transition_region_meta["box_max"] = box_max
            return (
                "    chargeRefineOuter {\n"
                "        type searchableBox;\n"
                f"        min ({box_min[0]:.6g} {box_min[1]:.6g} {box_min[2]:.6g});\n"
                f"        max ({box_max[0]:.6g} {box_max[1]:.6g} {box_max[2]:.6g});\n"
                "    }\n"
            )
        if shape == "Cylinder":
            r = float(dims.get("radius", 0.05))
            length = float(dims.get("length", 0.1))
            half_l = length / 2.0
            half_l_o = half_l + extent_m
            r_o = r + extent_m
            p1 = [cx, cy, cz]
            p2 = [cx, cy, cz]
            idx = {"X": 0, "Y": 1, "Z": 2}.get(getattr(inputs, "cylinder_axis", "Z"), 2)
            p1[idx] -= half_l_o
            p2[idx] += half_l_o
            self._last_transition_region_meta["transition_shape"] = "cylinder"
            self._last_transition_region_meta["cylinder_axis"] = getattr(inputs, "cylinder_axis", "Z")
            self._last_transition_region_meta["physical_inner_radius_m"] = r
            self._last_transition_region_meta["physical_inner_half_length_m"] = half_l
            self._last_transition_region_meta["effective_outer_radius_m"] = r_o
            self._last_transition_region_meta["effective_outer_half_length_m"] = half_l_o
            self._last_transition_region_meta["snappy_type"] = "searchableCylinder"
            self._last_transition_region_meta["outer_radius_m"] = r_o
            self._last_transition_region_meta["outer_half_length_m"] = half_l_o
            return (
                f"    chargeRefineOuter {{\n"
                f"        type searchableCylinder;\n"
                f"        point1 ({p1[0]:.6g} {p1[1]:.6g} {p1[2]:.6g});\n"
                f"        point2 ({p2[0]:.6g} {p2[1]:.6g} {p2[2]:.6g});\n"
                f"        radius {r_o:.6g};\n"
                f"    }}\n"
            )
        if shape == "Cuboid":
            if "length" in dims and "width" in dims and "height" in dims:
                hx = float(dims["length"]) / 2.0
                hy = float(dims["width"]) / 2.0
                hz = float(dims["height"]) / 2.0
            else:
                side = float(dims.get("side", 0.1))
                hx = hy = hz = side / 2.0
            x1, x2 = cx - hx - extent_m, cx + hx + extent_m
            y1, y2 = cy - hy - extent_m, cy + hy + extent_m
            z1, z2 = cz - hz - extent_m, cz + hz + extent_m
            self._last_transition_region_meta["transition_shape"] = "box"
            self._last_transition_region_meta["physical_half_extents_m"] = [hx, hy, hz]
            self._last_transition_region_meta["effective_box_min_m"] = [x1, y1, z1]
            self._last_transition_region_meta["effective_box_max_m"] = [x2, y2, z2]
            self._last_transition_region_meta["snappy_type"] = "searchableBox"
            self._last_transition_region_meta["box_min"] = [x1, y1, z1]
            self._last_transition_region_meta["box_max"] = [x2, y2, z2]
            return (
                f"    chargeRefineOuter {{\n"
                f"        type searchableBox;\n"
                f"        min ({x1:.6g} {y1:.6g} {z1:.6g});\n"
                f"        max ({x2:.6g} {y2:.6g} {z2:.6g});\n"
                f"    }}\n"
            )
        r = float(dims.get("radius", 0.05))
        outer_r = r + extent_m
        self._last_transition_region_meta["transition_shape"] = "sphere"
        self._last_transition_region_meta["physical_charge_radius_m"] = r
        self._last_transition_region_meta["effective_outer_radius_m"] = outer_r
        self._last_transition_region_meta["snappy_type"] = "searchableSphere"
        self._last_transition_region_meta["outer_radius_m"] = outer_r
        return (
            f"    chargeRefineOuter {{ type searchableSphere; centre ({cx:.6g} {cy:.6g} {cz:.6g}); "
            f"radius {outer_r:.6g}; }}\n"
        )


    def _refinement_role_warnings(self, inputs: CaseInputs3D) -> list:
        """Non-fatal hints for seed/AMR independence and obstacle/AMR gating."""
        out: list = []
        seed_plan = build_charge_seed_plan(inputs)
        seed = int(seed_plan.level_effective)
        amr_max = getattr(inputs, "dyn_refine_max", None)
        if amr_max is None:
            amr_max = getattr(inputs, "refine_max", 1)
        try:
            amr_max_i = max(1, int(amr_max))
        except (TypeError, ValueError):
            amr_max_i = 1
        # Seed vs Wave AMR levels are intentionally independent — informational only.
        if seed > 0 and seed != amr_max_i:
            out.append(seed_plan.independence_note)
        outer_lvl = outer_band_effective_level(inputs)
        if outer_lvl is not None and outer_lvl != amr_max_i:
            out.append(
                f"Outer band snappy level ({outer_lvl}) and runtime Wave AMR "
                f"maxRefinement ({amr_max_i}) are independent controls."
            )
        dyn_on = getattr(inputs, "enable_dyn_refine", None)
        if dyn_on is None:
            dyn_on = getattr(inputs, "enable_local_refinement", True)
        obs_on = getattr(inputs, "enable_obstacle_refine", None)
        if obs_on is None:
            obs_on = getattr(inputs, "enable_local_refinement", True)
        if obs_on and not dyn_on and getattr(inputs, "obstacles", None):
            out.append(
                "Obstacle/snappy refinement is on while runtime AMR is off; dynamic refinement applies only when AMR is enabled."
            )
        return out


    def _location_in_mesh_point(self, inputs: CaseInputs3D) -> tuple:
        """Return a point strictly inside the fluid domain for locationInMesh (snappyHexMesh).
        Nudges charge_center inward if it lies on any domain boundary to avoid empty-mesh failures."""
        lx, ly, lz = inputs.charge_center
        min_x, min_y, min_z = inputs.min_point
        max_x, max_y, max_z = inputs.max_point
        dx = max(getattr(inputs, "cell_size", 0.1), 1e-9)
        margin = dx * 1.1
        if abs(lz - min_z) < 1e-5:
            lz += margin
        elif abs(lz - max_z) < 1e-5:
            lz -= margin
        if abs(lx - min_x) < 1e-5:
            lx += margin
        elif abs(lx - max_x) < 1e-5:
            lx -= margin
        if abs(ly - min_y) < 1e-5:
            ly += margin
        elif abs(ly - max_y) < 1e-5:
            ly -= margin
        return (lx, ly, lz)


    def _setup_obstacles(self, case_dir: str, inputs: CaseInputs3D, dims: Optional[Dict[str, float]] = None):
        tri_surface_dir = os.path.join(case_dir, "constant", "triSurface")
        os.makedirs(tri_surface_dir, exist_ok=True)
        
        stl_names = []
        stl_base_names = []
        
        for i, obs in enumerate(inputs.obstacles):
            safe_name = f"obs{i}_{os.path.splitext(os.path.basename(obs.stl_path))[0]}.stl"
            base_name = safe_name[:-4]
            dst = os.path.join(tri_surface_dir, safe_name)
            try:
                if pv:
                    try:
                        mesh = pv.read(obs.stl_path)
                        if abs(obs.scale - 1.0) > 1e-6: mesh.scale([obs.scale]*3, inplace=True)
                        mesh.translate([obs.offset_x, obs.offset_y, obs.offset_z], inplace=True)
                        mesh.save(dst, binary=True)
                    except Exception as pv_err:
                        print(f"PyVista failed for {obs.stl_path}: {pv_err}; falling back to file copy.")
                        shutil.copy2(obs.stl_path, dst)
                else:
                    shutil.copy2(obs.stl_path, dst)
                stl_names.append(safe_name)
                stl_base_names.append(base_name)
            except Exception as e:
                raise RuntimeError(f"Cannot copy obstacle STL {obs.stl_path}: {e}") from e

        if not stl_names: return

        self._write_surface_features_dict(case_dir, stl_names, inputs)
        # Canonical path: constant/extendedFeatureEdgeMesh/<base>.extendedFeatureEdgeMesh
        # (OF9 surfaceFeatures outputs .extendedFeatureEdgeMesh, not .eMesh)
        # Force Unix line endings so bash 'while read' in Allrun does not pick up \r from CRLF.
        expected = os.path.join(case_dir, "system", "expectedFeatureEdges.txt")
        with open(expected, "w", encoding="utf-8", newline="\n") as f:
            for base_name in stl_base_names:
                f.write("constant/extendedFeatureEdgeMesh/" + base_name + ".extendedFeatureEdgeMesh\n")

        loc_pt = self._location_in_mesh_point(inputs)
        prov = getattr(inputs, "provenance", {}) or {}
        enable_obs = getattr(inputs, "enable_obstacle_refine", None)
        if prov.get("enable_obstacle_refine") == "UNSET":
            enable_obs = False  # do not add refinement when loaded case did not set it
        elif enable_obs is None:
            enable_obs = getattr(inputs, "enable_local_refinement", True)
        if enable_obs:
            rmin = getattr(inputs, "obstacle_refine_min", None) or getattr(inputs, "refine_min", 2)
            rmax = getattr(inputs, "obstacle_refine_max", None) or getattr(inputs, "refine_max", 3)
            rmax = max(rmin, rmax)
            ref_level = f"{rmin} {rmax}"
            feat_level = str(rmin)
        else:
            ref_level = "0 0"
            feat_level = "0"
        resolve_angle = getattr(inputs, "mesh_resolve_feature_angle", None) or getattr(inputs, "obstacle_feature_angle", 30)

        snappy = self._foam_header("snappyHexMeshDict", "dictionary", "system") + "\n"
        snappy += "castellatedMesh on;\nsnap on;\naddLayers off;\n\n"
        
        snappy += "geometry\n{\n"
        for idx, name in enumerate(stl_names):
            clean_name = name.replace(".", "_")
            # If STL was not pre-scaled by PyVista, add scale keyword for snappy
            obs = inputs.obstacles[idx] if idx < len(inputs.obstacles) else None
            obs_scale = obs.scale if obs and abs(obs.scale - 1.0) > 1e-6 else None
            if obs_scale is not None and not pv:
                # PyVista not available → snappy must apply the scale
                snappy += f'    "{clean_name}" {{ type triSurfaceMesh; file "{name}"; scale {obs_scale}; }}\n'
            else:
                snappy += f'    "{clean_name}" {{ type triSurfaceMesh; file "{name}"; }}\n'
        # Inner charge geometry (Inside > 0) and outer transition sphere are independent and additive.
        # snappy takes the per-cell maximum across all refinementRegions, so inner cells reach
        # inside_level and cells in the surrounding band reach outer_max.
        _snappy_pre_lv = self._snappy_charge_pre_level(inputs, dims) if dims else 0
        add_charge_outer, level_str = self._charge_outer_refine_levels(inputs)
        if _snappy_pre_lv > 0 and dims:
            snappy += self._snappy_charge_geometry_block(inputs, dims)
        if add_charge_outer and level_str and dims:
            snappy += self._charge_refine_outer_snappy_geometry_entry(inputs, dims)
        snappy += "};\n\n"

        n_cbl = max(1, min(10, getattr(inputs, "transition_cells", 2)))
        snappy += "castellatedMeshControls\n{\n"
        snappy += f"    maxLocalCells 10000000;\n    maxGlobalCells 200000000;\n    minRefinementCells 2;\n    maxLoadUnBalance 0.1;\n    nCellsBetweenLevels {n_cbl};\n"
        
        # OF9 snappyHexMesh searches for feature files in constant/extendedFeatureEdgeMesh/;
        # use just the filename (matches building3D reference format).
        snappy += "    features\n    (\n"
        for base_name in stl_base_names:
            snappy += f'        {{ file "{base_name}.extendedFeatureEdgeMesh"; level {feat_level}; }}\n'
        snappy += "    );\n"
        
        snappy += "    refinementSurfaces\n    {\n"
        for name in stl_names:
            clean_name = name.replace(".", "_")
            snappy += f'        "{clean_name}" {{ level ({ref_level}); patchInfo {{ type wall; }} }}\n'
        snappy += "    }\n"
        
        _ref_regions_obs = ""
        if _snappy_pre_lv > 0:
            _ref_regions_obs += f"        chargeRegionSnappy {{ mode inside; levels (({_snappy_pre_lv} {_snappy_pre_lv})); }}\n"
        if add_charge_outer and level_str:
            _ref_regions_obs += self._charge_outer_refinement_region_line(inputs, level_str)
        if _ref_regions_obs:
            snappy += f"    refinementRegions\n    {{\n{_ref_regions_obs}    }}\n"
        else:
            snappy += "    refinementRegions {\n    }\n"
        snappy += f"    resolveFeatureAngle {resolve_angle};\n    locationInMesh ({loc_pt[0]:.6f} {loc_pt[1]:.6f} {loc_pt[2]:.6f});\n    allowFreeStandingZoneFaces false;\n}}\n\n"
        n_solve = getattr(inputs, "mesh_n_solve_iter", None) or getattr(inputs, "obstacle_snap_iter", 100)
        n_feat_snap = getattr(inputs, "mesh_n_feature_snap_iter", None) or getattr(inputs, "obstacle_feature_snap_iter", 15)
        n_smooth_patch = getattr(inputs, "mesh_n_smooth_patch", None) if getattr(inputs, "mesh_n_smooth_patch", None) is not None else 3
        snap_tol = getattr(inputs, "mesh_snap_tolerance", None) if getattr(inputs, "mesh_snap_tolerance", None) is not None else 1.0
        n_relax = getattr(inputs, "mesh_n_relax_iter", None) if getattr(inputs, "mesh_n_relax_iter", None) is not None else 10
        expl = getattr(inputs, "mesh_explicit_feature_snap", None)
        expl = expl if expl is not None else False
        impl = getattr(inputs, "mesh_implicit_feature_snap", None)
        impl = impl if impl is not None else True
        multi = getattr(inputs, "mesh_multi_region_feature_snap", None)
        multi = multi if multi is not None else False
        snappy += ("snapControls\n{\n"
                   f"    nSmoothPatch {n_smooth_patch};\n"
                   f"    tolerance {snap_tol};\n"
                   f"    nSolveIter {n_solve};\n"
                   f"    nRelaxIter {n_relax};\n"
                   f"    nFeatureSnapIter {n_feat_snap};\n"
                   f"    implicitFeatureSnap {'true' if impl else 'false'};\n"
                   f"    explicitFeatureSnap {'true' if expl else 'false'};\n"
                   f"    multiRegionFeatureSnap {'true' if multi else 'false'};\n"
                   "}\n\n")
        
        snappy += ("addLayersControls\n{\n"
                   "    featureAngle 100;\n"          # building3D: 100 (was 130)
                   "    slipFeatureAngle 30;\n"
                   "    nLayerIter 50;\n"
                   "    nRelaxedIter 20;\n"           # building3D: 20 (was missing)
                   "    nRelaxIter 5;\n"              # building3D: 5 (was 3)
                   "    nGrow 0;\n"
                   "    nSmoothSurfaceNormals 1;\n"
                   "    nSmoothNormals 3;\n"
                   "    nSmoothThickness 10;\n"
                   "    maxFaceThicknessRatio 0.5;\n"
                   "    maxThicknessToMedialRatio 0.3;\n"
                   "    minMedialAxisAngle 90;\n"
                   "    nBufferCellsNoExtrude 0;\n"
                   "    layers {}\n"
                   "    relativeSizes true;\n"
                   "    expansionRatio 1.2;\n"
                   "    finalLayerThickness 0.5;\n"
                   "    minThickness 1e-3;\n"
                   "}\n")
        
        def _mq(k: str, default):
            v = getattr(inputs, k, None)
            return v if v is not None else default
        snappy += ("meshQualityControls\n{\n"
                   f"    maxNonOrtho {_mq('mesh_max_non_ortho', 65)};\n"
                   f"    maxBoundarySkewness {_mq('mesh_max_boundary_skewness', 20)};\n"
                   f"    maxInternalSkewness {_mq('mesh_max_internal_skewness', 4)};\n"
                   f"    maxConcave {_mq('mesh_max_concave', 80)};\n"
                   f"    minVol {_mq('mesh_min_vol', 1e-13)};\n"
                   f"    minTetQuality {_mq('mesh_min_tet_quality', 1e-15)};\n"
                   "    minArea -1;\n"
                   f"    minTwist {_mq('mesh_min_twist', 0.02)};\n"
                   f"    minDeterminant {_mq('mesh_min_determinant', 0.001)};\n"
                   f"    minFaceWeight {_mq('mesh_min_face_weight', 0.05)};\n"
                   f"    minVolRatio {_mq('mesh_min_vol_ratio', 0.01)};\n"
                   "    minTriangleTwist -1;\n"
                   f"    nSmoothScale {_mq('mesh_n_smooth_scale', 4)};\n"
                   f"    errorReduction {_mq('mesh_error_reduction', 0.75)};\n"
                   f"    relaxed {{ maxNonOrtho {_mq('mesh_relaxed_max_non_ortho', 75)}; }}\n"
                   "}\n"
                   "mergeTolerance 1e-6;\n")

        self._write_text(os.path.join(case_dir, "system", "snappyHexMeshDict"), snappy)


    def _write_snappy_charge_only(self, case_dir: str, inputs: CaseInputs3D, dims: Dict[str, float]) -> None:
        """Write snappyHexMeshDict for 3D with no obstacles. Charge outer refinement (if enabled) via refinementRegions."""
        content = self._foam_header("surfaceFeatureExtractDict", "dictionary", "system")
        content += "\nsurfaces\n(\n);\n\nincludedAngle 120;\n\nsubsetFeatures\n{\n    nonManifoldEdges yes;\n    openEdges yes;\n}\n"
        self._write_text(os.path.join(case_dir, "system", "surfaceFeaturesDict"), content)
        loc_pt = self._location_in_mesh_point(inputs)
        _snappy_pre_lv = self._snappy_charge_pre_level(inputs, dims)
        add_charge_outer, level_str = self._charge_outer_refine_levels(inputs)
        snappy = self._foam_header("snappyHexMeshDict", "dictionary", "system") + "\n"
        snappy += "castellatedMesh on;\nsnap on;\naddLayers off;\n\n"
        snappy += "geometry\n{\n"
        if _snappy_pre_lv > 0:
            snappy += self._snappy_charge_geometry_block(inputs, dims)
        if add_charge_outer and level_str:
            snappy += self._charge_refine_outer_snappy_geometry_entry(inputs, dims)
        snappy += "};\n\n"
        n_cbl = max(1, min(10, getattr(inputs, "transition_cells", 2)))
        snappy += "castellatedMeshControls\n{\n"
        snappy += f"    maxLocalCells 10000000;\n    maxGlobalCells 200000000;\n    minRefinementCells 2;\n    maxLoadUnBalance 0.1;\n    nCellsBetweenLevels {n_cbl};\n"
        snappy += "    features ();\n"
        snappy += "    refinementSurfaces\n    {\n    }\n"
        _ref_regions_no_obs = ""
        if _snappy_pre_lv > 0:
            _ref_regions_no_obs += f"        chargeRegionSnappy {{ mode inside; levels (({_snappy_pre_lv} {_snappy_pre_lv})); }}\n"
        if add_charge_outer and level_str:
            _ref_regions_no_obs += self._charge_outer_refinement_region_line(inputs, level_str)
        if _ref_regions_no_obs:
            snappy += f"    refinementRegions\n    {{\n{_ref_regions_no_obs}    }}\n"
        else:
            snappy += "    refinementRegions {\n    }\n"
        snappy += "    resolveFeatureAngle 30;\n"
        snappy += f"    locationInMesh ({loc_pt[0]:.6f} {loc_pt[1]:.6f} {loc_pt[2]:.6f});\n    allowFreeStandingZoneFaces false;\n}}\n\n"
        snappy += ("snapControls\n{\n"
                   "    nSmoothPatch 3;\n    tolerance 1.0;\n    nSolveIter 100;\n    nRelaxIter 10;\n"
                   "    nFeatureSnapIter 15;\n    implicitFeatureSnap true;\n    explicitFeatureSnap false;\n    multiRegionFeatureSnap false;\n}\n\n")
        snappy += ("addLayersControls\n{\n"
                   "    featureAngle 100;\n    slipFeatureAngle 30;\n    nLayerIter 50;\n    nRelaxedIter 20;\n    nRelaxIter 5;\n"
                   "    nGrow 0;\n    nSmoothSurfaceNormals 1;\n    nSmoothNormals 3;\n    nSmoothThickness 10;\n"
                   "    maxFaceThicknessRatio 0.5;\n    maxThicknessToMedialRatio 0.3;\n    minMedialAxisAngle 90;\n"
                   "    nBufferCellsNoExtrude 0;\n    layers {}\n    relativeSizes true;\n    expansionRatio 1.2;\n"
                   "    finalLayerThickness 0.5;\n    minThickness 1e-3;\n}\n")
        snappy += ("meshQualityControls\n{\n"
                   "    maxNonOrtho 65;\n    maxBoundarySkewness 20;\n    maxInternalSkewness 4;\n    maxConcave 80;\n"
                   "    minVol 1e-13;\n    minTetQuality 1e-15;\n    minArea -1;\n    minTwist 0.02;\n    minDeterminant 0.001;\n"
                   "    minFaceWeight 0.05;\n    minVolRatio 0.01;\n    minTriangleTwist -1;\n    nSmoothScale 4;\n"
                   "    errorReduction 0.75;\n    relaxed { maxNonOrtho 75; }\n}\nmergeTolerance 1e-6;\n")
        self._write_text(os.path.join(case_dir, "system", "snappyHexMeshDict"), snappy)


    def _get_obstacle_patch_names(self, inputs: CaseInputs3D) -> list:
        """Return patch names that snappyHexMesh will create for obstacles (same as in snappyHexMeshDict)."""
        names = []
        for i, obs in enumerate(inputs.obstacles):
            base = os.path.splitext(os.path.basename(obs.stl_path))[0]
            safe_name = f"obs{i}_{base}.stl"
            clean_name = safe_name.replace(".", "_")
            names.append(clean_name)
        return names


    def _calculate_charge_dimensions(self, inputs: CaseInputs3D) -> Dict[str, float]:
        """Authoritative physical dims (mass/ρ/L/D for cylindericalMassToCell)."""
        from physical_charge_geometry import dims_dict_from_inputs

        return dims_dict_from_inputs(inputs)


    def _validate_charge_position(
        self,
        inputs: CaseInputs3D,
        charge_radius: float,
        half_extent_axis: Optional[float] = None,
    ) -> None:
        """Validate charge position: do NOT adjust. Record if charge is outside domain for Info panel."""
        if getattr(inputs, "charge_shape", "") == "Hemisphere":
            from physical_charge_geometry import hemisphere_ground_face

            _face, normal = hemisphere_ground_face(inputs)
            cx, cy, cz = inputs.charge_center
            min_x, min_y, min_z = inputs.min_point
            max_x, max_y, max_z = inputs.max_point
            # The ground face is the support plane. Extent opposite the inward
            # normal is outside the domain by construction and is not a clip.
            samples = []
            for axis, component in enumerate(normal):
                centre = (cx, cy, cz)[axis]
                low, high = (min_x, min_y, min_z)[axis], (max_x, max_y, max_z)[axis]
                if component > 0.5:
                    samples.append(centre + charge_radius <= high + 1e-8)
                elif component < -0.5:
                    samples.append(centre - charge_radius >= low - 1e-8)
                else:
                    samples.append(centre - charge_radius >= low - 1e-8 and centre + charge_radius <= high + 1e-8)
            if not all(samples):
                self._charge_clipped_by_domain = True
                self._charge_warnings.append(
                    "The hemisphere does not fit inside the domain on the reflecting side of its ground face."
                )
            return

        cx, cy, cz = inputs.charge_center
        min_x, min_y, min_z = inputs.min_point
        max_x, max_y, max_z = inputs.max_point
        center_inside = (min_x <= cx <= max_x and min_y <= cy <= max_y and min_z <= cz <= max_z)
        # Check if charge extent (center ± radius or half_length) goes outside
        extent = charge_radius if half_extent_axis is None else max(charge_radius, half_extent_axis)
        outside = (
            cx - extent < min_x or cx + extent > max_x
            or cy - extent < min_y or cy + extent > max_y
            or cz - extent < min_z or cz + extent > max_z
        )
        if outside or not center_inside:
            self._charge_clipped_by_domain = True
            msg = "Charge center or geometry extends outside domain."
            if not center_inside:
                msg = "Charge center is outside domain."
            self._charge_warnings.append(msg)
            import sys
            print(f"\n⚠️  3D WARNING: {msg} Proceeding with user-defined position.", file=sys.stderr)


    def _write_block_mesh_3d(self, case_dir: str, inputs: CaseInputs3D) -> None:
        sys_dir = os.path.join(case_dir, "system")
        min_p = inputs.min_point
        max_p = inputs.max_point

        sz = max(1e-6, inputs.cell_size)
        nx = max(1, int(round(abs(max_p[0] - min_p[0]) / sz)))
        ny = max(1, int(round(abs(max_p[1] - min_p[1]) / sz)))
        nz = max(1, int(round(abs(max_p[2] - min_p[2]) / sz)))

        def get_type(key: str) -> str:
            val = inputs.boundaries.get(key, "Transmitting")
            return "wall" if val == "Reflecting" else "patch"

        # Vertices: 0-3 bottom (zmin), 4-7 top (zmax). Standard OpenFOAM hex order.
        lines = [
            self._foam_header("blockMeshDict", "dictionary", location="system"),
            "convertToMeters 1;",
            "",
            "vertices",
            "(",
            f"    ({min_p[0]} {min_p[1]} {min_p[2]})",
            f"    ({max_p[0]} {min_p[1]} {min_p[2]})",
            f"    ({max_p[0]} {max_p[1]} {min_p[2]})",
            f"    ({min_p[0]} {max_p[1]} {min_p[2]})",
            f"    ({min_p[0]} {min_p[1]} {max_p[2]})",
            f"    ({max_p[0]} {min_p[1]} {max_p[2]})",
            f"    ({max_p[0]} {max_p[1]} {max_p[2]})",
            f"    ({min_p[0]} {max_p[1]} {max_p[2]})",
            ");",
            "",
            "blocks",
            "(",
            f"    hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading (1 1 1)",
            ");",
            "",
            "edges",
            "(",
            ");",
            "",
            "boundary",
            "(",
        ]
        # Boundary patches: one per face, multi-line format like reference.
        patches = [
            ("minX", (0, 4, 7, 3), get_type("minX")),
            ("maxX", (1, 2, 6, 5), get_type("maxX")),
            ("minY", (0, 1, 5, 4), get_type("minY")),
            ("maxY", (3, 7, 6, 2), get_type("maxY")),
            ("minZ", (0, 3, 2, 1), get_type("minZ")),
            ("maxZ", (4, 5, 6, 7), get_type("maxZ")),
        ]
        for name, face_verts, btype in patches:
            v0, v1, v2, v3 = face_verts
            lines.append(f"    {name}")
            lines.append("    {")
            lines.append(f"        type {btype};")
            lines.append("        faces")
            lines.append("        (")
            lines.append(f"            ({v0} {v1} {v2} {v3})")
            lines.append("        );")
            lines.append("    }")
        lines.append(");")
        lines.append("")
        lines.append("mergePatchPairs")
        lines.append("(")
        lines.append(");")
        lines.append("")
        self._write_text(os.path.join(sys_dir, "blockMeshDict"), "\n".join(lines))


    def _write_relief_panel(self, case_dir: str, inputs: CaseInputs3D) -> None:
        """Write the installed burst-patch dictionary, or remove it when the panel is off."""
        path = os.path.join(case_dir, "system", "createBafflesDict")
        note = os.path.join(case_dir, "ggui_relief.json")
        topo = os.path.join(case_dir, "system", "topoSetDict")
        if not getattr(inputs, "relief_enabled", False):
            for stale in (path, note, topo):
                if os.path.isfile(stale):
                    try:
                        os.remove(stale)
                    except OSError:
                        pass
            return
        from validation.burst_panel import (
            create_baffles_dict,
            criterion_description,
            relief_side_points,
            topo_set_dict,
        )

        use_delta = bool(getattr(inputs, "relief_use_delta", False))
        cell = max(float(inputs.cell_size), 1e-9)
        sides = relief_side_points(inputs.min_point, inputs.max_point, cell)
        plane = sides["plane"]
        xmin, ymin, zmin = (float(v) for v in inputs.min_point)
        xmax, ymax, zmax = (float(v) for v in inputs.max_point)
        box = (
            plane - 0.25 * cell,
            ymin,
            zmin,
            plane + 0.25 * cell,
            ymax,
            zmax,
        )
        self._write_text(
            os.path.join(case_dir, "system", "topoSetDict"),
            self._foam_header("topoSetDict", "dictionary", location="system") + "\n" + topo_set_dict(zone_name=str(inputs.relief_zone or "relief"), box=box),
        )
        body = create_baffles_dict(
            zone_name=str(getattr(inputs, "relief_zone", "relief") or "relief"),
            p_burst_pa=float(getattr(inputs, "relief_p_burst", 500000.0)),
            partial_burst=bool(getattr(inputs, "relief_partial", True)),
            use_delta=use_delta,
        )
        content = self._foam_header("createBafflesDict", "dictionary", location="system") + "\n" + body
        self._write_text(path, content)
        import json
        with open(note, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "criterion": criterion_description(use_delta=use_delta),
                    "pBurst_Pa": float(inputs.relief_p_burst),
                    "useDelta": use_delta,
                    "partialBurst": bool(inputs.relief_partial),
                    "zone": inputs.relief_zone,
                    "plane_x_m": plane,
                    "upstream": list(sides["upstream"]),
                    "downstream": list(sides["downstream"]),
                    "p_atm": float(getattr(inputs, "p_atm", 101325.0)),
                },
                handle,
                indent=2,
            )
            handle.write("\n")


    def _expected_emesh_list(self, case_dir: str) -> list:
        """Return list of expected feature edge mesh paths (canonical constant/extendedFeatureEdgeMesh/<base>.extendedFeatureEdgeMesh) for GUI info."""
        p = os.path.join(case_dir, "system", "expectedFeatureEdges.txt")
        if not os.path.isfile(p):
            return []
        with open(p, "r", encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]


    def _write_check_internal_patch_sh(self, case_dir: str) -> None:
        """Write check_internal_patch.sh for OF9 addEmptyPatch/0 consistency (all 3D cases with snappy)."""
        script = r'''#!/usr/bin/env bash
# Preflight: internalPatch must exist in mesh and in all required 0/* boundaryField (OF9 addEmptyPatch consistency)
set -e
BOUNDARY="constant/polyMesh/boundary"
if [ ! -f "$BOUNDARY" ]; then
  echo "FATAL: internalPatch preflight: $BOUNDARY missing."
  exit 1
fi
if ! grep -q "internalPatch" "$BOUNDARY"; then
  echo "FATAL: internalPatch missing in mesh boundary. Run addEmptyPatch before restore 0 / changeDictionary."
  exit 1
fi
for f in 0/U 0/T 0/p 0/alpha.c4 0/rho.c4 0/rho.air; do
  if [ -f "$f" ] && ! grep -q "internalPatch" "$f"; then
    echo "FATAL: $f missing boundaryField internalPatch. Run changeDictionary after addEmptyPatch and 0 restore."
    exit 1
  fi
done
echo "internalPatch preflight: OK"
'''
        self._write_text(os.path.join(case_dir, "check_internal_patch.sh"), script)
