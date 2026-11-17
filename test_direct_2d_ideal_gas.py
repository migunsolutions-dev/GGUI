"""Direct 2D Ideal-Gas is a single-phase burst and does not alter JWL or remap."""
import json
import os
import tempfile
import unittest
from dataclasses import replace

from generator_2d import Generator2D
from ig_source_state import GAMMA_IDEAL_GAS, CV_IDEAL_GAS, direct_axisymmetric_burst
from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL, SOURCE_MODEL_LABELS
from models_2d import CaseInputs2D
from project_io import _case_inputs_2d_from_dict


def _read(case, name):
    with open(os.path.join(case, name), encoding="utf-8") as handle:
        return handle.read()


class DirectIdealGasTests(unittest.TestCase):
    def test_label_and_old_identity(self):
        self.assertEqual(SOURCE_MODEL_LABELS[SOURCE_MODEL_IG], "Ideal-Gas")
        self.assertEqual(SOURCE_MODEL_IG, "IG_ISOTHERMAL_BURST")
        self.assertEqual(SOURCE_MODEL_LABELS[SOURCE_MODEL_JWL], "JWL Detonation")
        loaded = _case_inputs_2d_from_dict({"radius": 1.5, "height": 1.5})
        self.assertEqual(loaded.source_model, SOURCE_MODEL_JWL)

    def test_burst_matches_one_d_energy_rule(self):
        burst = direct_axisymmetric_burst(
            mass_kg=1.0,
            rho_charge=1630.0,
            energy_j_per_kg=4.29e6,
            p_atm=101325.0,
            t_atm=288.15,
        )
        self.assertAlmostEqual(burst.gamma, GAMMA_IDEAL_GAS)
        self.assertAlmostEqual(burst.cv, CV_IDEAL_GAS)
        self.assertAlmostEqual(burst.volume_m3, 1.0 / 1630.0)
        self.assertAlmostEqual(burst.rho_source * burst.volume_m3, 1.0)
        self.assertAlmostEqual(burst.e_source, burst.cv * burst.t_ambient + 4.29e6)
        self.assertAlmostEqual(burst.t_source, burst.e_source / burst.cv)
        self.assertAlmostEqual(
            burst.p_source, (burst.gamma - 1.0) * burst.rho_source * burst.e_source
        )
        self.assertAlmostEqual(
            burst.p_ambient, (burst.gamma - 1.0) * burst.rho_ambient * burst.e_ambient
        )
        self.assertGreater(burst.t_source, burst.t_ambient)

    def test_selected_volume_matches_openfoam_cell_volumes(self):
        from axisymmetric_2d import (
            align_axisymmetric_domain,
            direct_sphere_selected_volume_m3,
        )

        from ig_source_state import charge_geometry

        radius = charge_geometry(1.0, 1630.0, 4.29e6).radius_m
        domain = align_axisymmetric_domain(0.30, 0.40, 0.015)
        count, volume = direct_sphere_selected_volume_m3(
            domain, centre_height_m=0.20, radius_m=radius
        )
        self.assertEqual(count, 18)
        self.assertAlmostEqual(volume * 1630.0, 0.8597538336533372, places=9)
        from axisymmetric_2d import initialization_charge_notice

        notice = initialization_charge_notice(
            source="Direct Charge",
            method="Ideal-Gas",
            mesh_mode="Fixed Mesh",
            nominal_density=1630.0,
            requested_mass=1.0,
            selected_cells=count,
            selected_volume_m3=volume,
        )
        self.assertIn("Charge density stays 1630 kg/m³", notice)
        self.assertIn("-14.02%", notice)
        self.assertIn("0.8598 kg", notice)
        self.assertNotIn("1896", notice)
        jwl_notice = initialization_charge_notice(
            source="Direct Charge",
            method="JWL",
            mesh_mode="Fixed Mesh",
            nominal_density=1630.0,
            requested_mass=1.0,
            selected_cells=count,
            selected_volume_m3=volume,
        )
        self.assertIn("0.8598 kg", jwl_notice)
        self.assertIn("Requested mass is 1 kg", jwl_notice)
        self.assertIn("-14.02%", jwl_notice)
        self.assertIn("times 36", notice)

    def test_measured_sector_mass_uses_the_wedge_factor(self):
        import os
        import tempfile

        from charge_mass_2d import REVOLUTION_FACTOR, WEDGE_TO_CIRCULAR, measure_jwl_charge

        self.assertAlmostEqual(WEDGE_TO_CIRCULAR, 0.994932, places=5)
        self.assertEqual(REVOLUTION_FACTOR, 36.0)
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "0"))
            for name, values in (
                ("alpha.c4", (0, 1, 0.5)),
                ("rho.c4", (1630, 1630, 1630)),
                ("V", (1.0e-6, 2.0e-6, 4.0e-6)),
            ):
                body = "\n".join(str(v) for v in values)
                with open(os.path.join(root, "0", name), "w", encoding="utf-8") as handle:
                    handle.write(
                        "internalField nonuniform List<scalar>\n"
                        f"{len(values)}\n(\n{body}\n);\n"
                    )
            stats = measure_jwl_charge(
                root, prescribed_density=1630.0, requested_mass=1.0
            )
            with open(os.path.join(root, "0", "rho.c4"), "w", encoding="utf-8") as handle:
                handle.write("internalField uniform 1630;\n")
            uniform_rho = measure_jwl_charge(
                root, prescribed_density=1630.0, requested_mass=1.0
            )
        # Active charge: 1*2e-6 + 0.5*4e-6 = 4e-6 m³ sector.
        self.assertAlmostEqual(stats["sector_volume_m3"], 4.0e-6, places=12)
        self.assertAlmostEqual(stats["sector_mass_kg"], 1630.0 * 4.0e-6, places=12)
        self.assertAlmostEqual(
            stats["represented_mass_kg"], 1630.0 * 4.0e-6 * 36.0, places=9
        )
        self.assertTrue(stats["density_matches_prescribed"])
        self.assertEqual(stats["field_density_max_kg_m3"], 1630.0)
        self.assertTrue(uniform_rho["density_matches_prescribed"])
        self.assertAlmostEqual(uniform_rho["sector_volume_m3"], 4.0e-6, places=12)

    def test_direct_case_is_single_phase_and_jwl_is_unchanged(self):
        with tempfile.TemporaryDirectory() as root:
            gen = Generator2D(root)
            ig = gen.generate(
                "ig",
                replace(
                    CaseInputs2D(),
                    source_model=SOURCE_MODEL_IG,
                    mesh_mode="Fixed Mesh",
                    cell_size=0.015,
                    radius=0.30,
                    height=0.30,
                    height_of_burst=0.15,
                    mass_kg=1.0,
                    rho_charge=1630.0,
                    energy_j_per_kg=4.29e6,
                ),
            )
            phase = _read(ig, "constant/phaseProperties")
            schemes = _read(ig, "system/fvSchemes")
            fields = _read(ig, "system/setFieldsDict")
            self.assertIn("equationOfState idealGas", phase)
            self.assertIn("gamma 1.4", phase)
            self.assertIn("Cv 718", phase)
            self.assertNotIn("phases", phase)
            for banned in (
                "JWL",
                "BirchMurnaghan3",
                "pressureBased",
                "activationModel",
                "lambda",
                "Esref",
                "c4",
            ):
                self.assertNotIn(banned, phase)
            self.assertIn("timeIntegrator Euler", schemes)
            self.assertIn("fluxScheme Tadmor", schemes)
            self.assertIn('"reconstruct(U)" vanLeer', schemes)
            self.assertNotIn("lambda.c4", schemes)
            self.assertNotIn("alpha.c4", fields)
            self.assertIn("sphereToCell", fields)
            meta = json.loads(_read(ig, "case_2d.json"))
            recorded = meta["ideal_gas_source"]
            self.assertGreater(recorded["selected_cells"], 0)
            self.assertEqual(recorded["initialized_density_kg_m3"], 1630.0)
            self.assertAlmostEqual(
                recorded["represented_mass_kg"],
                1630.0 * recorded["selected_volume_m3"],
                places=9,
            )
            self.assertIn("volScalarFieldValuerho1630", fields.replace(" ", ""))
            self.assertIn("setFields", Generator2D(root).initialization_command(
                replace(CaseInputs2D(), source_model=SOURCE_MODEL_IG, mesh_mode="Fixed Mesh")
            ))
            partial_cmd = Generator2D(root).initialization_command(
                replace(
                    CaseInputs2D(),
                    source_model=SOURCE_MODEL_IG,
                    mesh_mode="Fixed Mesh",
                    partial_cell_initialization=True,
                    initialization_source="Direct Charge",
                )
            )
            self.assertNotIn("setFields", partial_cmd)
            self.assertIn("writeCellVolumes", partial_cmd)
            from material_catalog import MATERIALS

            self.assertEqual(MATERIALS["TNT"]["rho"], 1630)
            self.assertNotIn("JWL", _read(ig, "0.orig/p"))
            self.assertFalse(os.path.isfile(os.path.join(ig, "0.orig", "alpha.c4")))

            jwl = gen.generate(
                "jwl",
                replace(
                    CaseInputs2D(),
                    mesh_mode="Fixed Mesh",
                    cell_size=0.015,
                    radius=0.30,
                    height=0.30,
                    height_of_burst=0.15,
                    detonation_height=0.15,
                ),
            )
            jwl_phase = _read(jwl, "constant/phaseProperties")
            self.assertIn("BirchMurnaghan3", jwl_phase)
            self.assertIn("pressureBased", jwl_phase)
            self.assertIn("equationOfState JWL", jwl_phase)
            self.assertIn("Esref -5048371.41227", jwl_phase)
            self.assertIn("timeIntegrator Euler", _read(jwl, "system/fvSchemes"))
            self.assertIn("div(alphaRhoPhi.c4,lambda.c4) Gauss linear", _read(jwl, "system/fvSchemes"))


if __name__ == "__main__":
    unittest.main()
