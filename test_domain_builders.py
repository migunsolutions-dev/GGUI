"""Focused checks for the frozen domain scheme, boundary, explosive, and gauge text."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from domain.boundaries import (
    boundary_block_3d,
    scalar_boundary_1d,
    scalar_boundary_2d,
    vector_boundary_1d,
    vector_boundary_2d,
)
from bm3_reactant_energy import reactant_esref
from domain.explosives import BIRCH_MURNAGHAN, jwl_eos_1d, jwl_eos_2d, jwl_eos_3d
from domain.gauges import probes_block_1d, probes_block_2d, probes_block_3d
from domain.schemes import fv_schemes_body, fv_solution_body
from material_catalog import JWL_PARAMETERS
from models import BOUNDARY_1D_REFLECT, BOUNDARY_1D_TERMINATE, SOURCE_MODEL_IG, SOURCE_MODEL_JWL

_ROOT = Path(__file__).resolve().parent
_BANNED_IMPORT_PREFIXES = (
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "pyvista",
    "solver_runner",
    "tab_",
    "main_new",
    "generator_",
)


class DomainImportTests(unittest.TestCase):
    def test_domain_package_has_no_ui_or_solver_imports(self):
        offenders = []
        for path in sorted((_ROOT / "domain").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    modules = [node.module or ""]
                else:
                    continue
                for module in modules:
                    if module.startswith(_BANNED_IMPORT_PREFIXES):
                        offenders.append(f"{path.name}: {module}")
        self.assertEqual(offenders, [])


class SchemeTextTests(unittest.TestCase):
    def test_each_dimension_keeps_its_historical_scheme_text(self):
        one_jwl = fv_schemes_body("1D", SOURCE_MODEL_JWL)
        one_ig = fv_schemes_body("1D", SOURCE_MODEL_IG)
        two_jwl = fv_schemes_body("2D", SOURCE_MODEL_JWL)
        two_ig = fv_schemes_body("2D", SOURCE_MODEL_IG)
        three = fv_schemes_body("3D", SOURCE_MODEL_JWL)

        self.assertIn("fluxScheme      Tadmor;", one_jwl)
        self.assertIn("timeIntegrator RK2SSP;", one_jwl)
        self.assertNotIn("timeIntegrator RK2SSP 3;", one_jwl)
        self.assertIn("div(alphaRhoPhi.c4,lambda.c4) Gauss linear;", one_jwl)
        self.assertIn('"reconstruct(alpha.c4)" vanLeer;', one_jwl)
        self.assertNotIn("alpha.c4", one_ig)
        self.assertNotIn("lambda.c4", one_ig)
        self.assertIn("fluxScheme      Tadmor;", one_ig)

        self.assertIn("\nfluxScheme Tadmor;\n", two_jwl)
        self.assertNotIn("fluxScheme      Tadmor;", two_jwl)
        self.assertIn("timeIntegrator Euler;", two_jwl)
        self.assertIn("div(alphaRhoPhi.c4,lambda.c4) Gauss linear;", two_jwl)
        self.assertNotIn("Kurganov", two_jwl)
        self.assertNotIn("RK2SSP", two_jwl)
        self.assertNotIn("Riemann", two_jwl)
        self.assertNotIn("reconstruct(alpha.c4)", two_ig)
        self.assertIn("timeIntegrator Euler;", two_ig)

        self.assertIn("fluxScheme Kurganov;", three)
        self.assertIn("timeIntegrator RK2SSP 3;", three)
        self.assertIn("quadraticMUSCL Minmod", three)
        self.assertIn("div(alphaRhoPhi.c4,lambda.c4) Riemann;", three)
        self.assertNotIn("reconstruct(alpha)", one_jwl)

        self.assertIn("PIMPLE", fv_solution_body("1D", SOURCE_MODEL_JWL))
        self.assertIn("solver PCG;", fv_solution_body("2D", SOURCE_MODEL_IG))
        three_sol = fv_solution_body("3D", SOURCE_MODEL_JWL)
        self.assertIn('solver diagonal;', three_sol)
        self.assertNotIn("PIMPLE", three_sol)
        self.assertNotIn("PCG", three_sol)

    def test_ideal_gas_and_jwl_share_fvsolution_inside_one_dimension(self):
        self.assertEqual(
            fv_solution_body("1D", SOURCE_MODEL_IG),
            fv_solution_body("1D", SOURCE_MODEL_JWL),
        )
        self.assertEqual(
            fv_solution_body("2D", SOURCE_MODEL_IG),
            fv_solution_body("2D", SOURCE_MODEL_JWL),
        )
        self.assertNotEqual(
            fv_solution_body("1D", SOURCE_MODEL_JWL),
            fv_solution_body("2D", SOURCE_MODEL_JWL),
        )

    def test_three_d_has_no_ideal_gas_scheme(self):
        with self.assertRaises(ValueError):
            fv_schemes_body("3D", SOURCE_MODEL_IG)
        with self.assertRaises(ValueError):
            fv_solution_body("3D", SOURCE_MODEL_IG)


class BoundaryTextTests(unittest.TestCase):
    def test_1d_outlet_types(self):
        opened = scalar_boundary_1d("p", BOUNDARY_1D_TERMINATE, 101325.0)
        self.assertEqual(
            opened,
            "boundaryField\n{\n"
            "    origin { type symmetry; }\n"
            "    outlet { type pressureWaveTransmissive; value uniform 101325.0; }\n"
            "    axis { type symmetry; }\n"
            "    outerCone { type symmetry; }\n"
            "    wedgeFront { type wedge; }\n"
            "    wedgeBack { type wedge; }\n"
            "}\n",
        )
        reflected = vector_boundary_1d(BOUNDARY_1D_REFLECT)
        self.assertIn("outlet { type slip; }", reflected)
        self.assertNotIn("pressureWaveTransmissive", reflected)
        self.assertNotIn("inletOutlet", opened)

    def test_2d_open_pressure_uses_twelve_digit_general_format(self):
        text = scalar_boundary_2d("p", 101325.0, "Reflecting slip wall", "Open", "Open")
        self.assertIn(
            "outerRadius { type pressureWaveTransmissive; value uniform 101325; }",
            text,
        )
        self.assertIn("ground { type zeroGradient; }", text)
        self.assertIn("defaultFaces { type empty; }", text)
        velocity = vector_boundary_2d("Reflecting slip wall", "Reflecting slip wall", "Open")
        self.assertIn("ground { type slip; }", velocity)
        self.assertIn("top { type zeroGradient; }", velocity)
        self.assertNotIn("inletOutlet", text)

    def test_3d_transmitting_stays_inlet_outlet_and_keeps_face_order(self):
        text = boundary_block_3d(
            "101325.0",
            is_vector=False,
            boundaries={
                "minX": "Reflecting",
                "maxZ": "Transmitting",
                "extraFace": "Transmitting",
            },
            obstacle_patch_names=["obs0_wall"],
        )
        self.assertLess(text.index("minX"), text.index("maxX"))
        self.assertLess(text.index("maxZ"), text.index("extraFace"))
        self.assertLess(text.index("extraFace"), text.index("obs0_wall"))
        self.assertIn("minX\n    {\n        type            zeroGradient;", text)
        self.assertIn("maxZ\n    {\n        type            inletOutlet;", text)
        self.assertIn("inletValue      uniform 101325.0;", text)
        self.assertNotIn("pressureWaveTransmissive", text)
        velocity = boundary_block_3d(" (0 0 0)", is_vector=True, boundaries={"minX": "Reflecting"})
        self.assertIn("minX\n    {\n        type            slip;", velocity)
        self.assertIn("obs0_wall\n    {\n        type            slip;", boundary_block_3d(
            "(0 0 0)", is_vector=True, obstacle_patch_names=["obs0_wall"]
        ))


class ExplosiveTextTests(unittest.TestCase):
    def test_birch_murnaghan_tokens_are_shared_and_not_reformatted(self):
        self.assertEqual(BIRCH_MURNAGHAN.k0, "8.04e9")
        self.assertEqual(BIRCH_MURNAGHAN.p_ref, "101298")
        self.assertEqual(BIRCH_MURNAGHAN.k0_prime, "7.97")
        token = "K0 8.04e9; K0Prime 7.97;"
        props = {
            "A": 609.77e9,
            "B": 12.95e9,
            "R1": 4.5,
            "R2": 1.4,
            "omega": 0.25,
        }
        one = jwl_eos_1d(props, 4.52e6, 1601.0, (0.0, 0.0, 0.0), 0.01, material_name="C4")
        two = jwl_eos_2d(
            material_name="C4",
            material_props=None,
            rho_charge=1601.0,
            energy_j_per_kg=4.52e6,
            p_atm=101325.0,
            remap=False,
            point_y=0.5,
            cell_size=0.01,
            dyn_refine_max=1,
        )
        three = jwl_eos_3d(
            material_name="C4",
            material_props=None,
            rho_charge=1601.0,
            energy_j_per_kg=4.52e6,
            p_atm=101325.0,
            remap_enabled=False,
            use_com=True,
            point=(0.0, 0.0, 0.0),
            ign_radius=0.05,
        )
        for body in (one, two, three):
            self.assertIn(token, body)
            self.assertIn("Gamma 0.25; pRef 101298;", body)
        esref = f"Esref {reactant_esref(1601.0):.12g}"
        for body in (one, two, three):
            self.assertIn(esref, body)
            reactants, _, rest = body.partition("products")
            self.assertEqual(reactants.count("Esref"), 1)
            self.assertNotIn("Esref", rest)
        self.assertIn("A 609770000000.0;", one)
        self.assertIn(f"A {JWL_PARAMETERS['C4']['A']:.12g};", two)
        self.assertNotIn("A 609770000000.0;", two)
        self.assertIn(f"A {JWL_PARAMETERS['C4']['A']:.4g};", three)
        self.assertIn("thermo ePolynomial; equationOfState JWL;", three)
        self.assertNotIn("8040000000", one + two + three)


class GaugeTextTests(unittest.TestCase):
    def test_probe_blocks_keep_per_dimension_formatting(self):
        one = probes_block_1d([(0.1, 0.2, 0.0)], "p impulse", 25)
        self.assertTrue(one.startswith("    probes1d\n"))
        self.assertIn("writeInterval   25;", one)
        self.assertIn("(0.1 0.2 0)", one)
        two = probes_block_2d([(0.2, 0.7)], ["p", "alpha.c4"])
        self.assertIn("\n    probes2d\n", two)
        self.assertIn("fields (p alpha.c4);", two)
        self.assertIn("(0.2 0.7 0)", two)
        self.assertEqual(probes_block_2d([], ["p"]), "")

    def test_3d_amr_omits_the_function_object_and_returns_the_json_record(self):
        block, record = probes_block_3d(
            [(0.1, 0.2, 0.3), (1.0, 0.0, 2.0)],
            ("p", "U"),
            amr=True,
        )
        self.assertEqual(block, "")
        self.assertEqual(record["probeLocations"], [[0.1, 0.2, 0.3], [1.0, 0.0, 2.0]])
        self.assertIn("probes::updateMesh", record["reason"])
        self.assertNotIn("fields", record)
        written, none_record = probes_block_3d([(0.1, 0.2, 1.5)], ("p", "U"), amr=False)
        self.assertIsNone(none_record)
        self.assertIn("probes3d", written)
        self.assertIn("fields          (p U);", written)
        self.assertIn("(0.1 0.2 1.5)", written)
        empty, empty_record = probes_block_3d([], ("p",), amr=True)
        self.assertEqual(empty, "")
        self.assertIsNone(empty_record)


if __name__ == "__main__":
    unittest.main()
