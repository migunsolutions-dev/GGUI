"""Generated dictionaries stay byte-identical after generators call domain/."""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from dataclasses import replace

from generator_1d import Generator1D
from generator_2d import Generator2D
from generator_3d import Generator3D
from models import BOUNDARY_1D_REFLECT, BOUNDARY_1D_TERMINATE, SOURCE_MODEL_IG
from models_2d import CaseInputs2D, ProbePoint2D
from test_generator_1d import _inputs, _rec
from test_generator_3d import _minimal

# SHA-256 of the dictionaries this split rewires. dynamicMeshDict is included
# so the AMR writers stay untouched. controlDict is omitted: automatic
# validation radii follow the screen DPI, so that file is not a stable byte
# lock. Probe-block formatting is checked with fixed coordinates in
# test_domain_builders.py. 1D and 3D phaseProperties include reactant Esref,
# so those digests are the post-Esref bytes. Every other digest is unchanged.
_EXPECTED = {
    "1d_terminate": {
        "0.orig/p": "f63e8be14d6ac7f478138b2352e3670b41deb1aaf0325c6620a798f737f79512",
        "0.orig/U": "bab7939e5a4dda60b467e02468b55e675831473f702d6d45589d04a59e8286cf",
        "constant/phaseProperties": "55b5fb8c917c14be468032396b4b50f092f2b6b182dc9b881765b6103405a993",
        "constant/dynamicMeshDict": "e50bc10470d0e9fff7e9babfb9704fb49e05dce0f27deb6dbe3b34fcef48ddb3",
        "system/fvSchemes": "0130c38d77e7c0a921dfe784e152d77198561fd6889ab6bb28287ea8e7395827",
        "system/fvSolution": "11c5f0f010632f028a727727e4a5cbda9c857e455b94bc63b5fd7bbf857bb430",
    },
    "1d_reflect": {
        "0.orig/p": "0a43278a03126a7deb43c6ee77cdfdfcc311cc188a2e8d593ed5556f34091f7d",
        "0.orig/U": "bea6e76abdcb761039874ffdf19027521e2f01669e724831852dbda2b54ee4a8",
        "system/fvSchemes": "0130c38d77e7c0a921dfe784e152d77198561fd6889ab6bb28287ea8e7395827",
    },
    "1d_ig": {
        "0.orig/rho": "2e888c40c9b3334d11f14938dabd7c989827f86536c69444d8218e9f9a619868",
        "constant/phaseProperties": "3b60dff9e51b0922cbc21f738126b4dde539b5566df4af18d1b8db7315b96e19",
        "system/fvSchemes": "98ad47d8a62dbaceac9f7b16d72266c7c41a1c3e81e9b275485f4834e123490d",
        "system/fvSolution": "11c5f0f010632f028a727727e4a5cbda9c857e455b94bc63b5fd7bbf857bb430",
    },
    "1d_gauges": {
        "constant/phaseProperties": "55b5fb8c917c14be468032396b4b50f092f2b6b182dc9b881765b6103405a993",
        "system/fvSchemes": "0130c38d77e7c0a921dfe784e152d77198561fd6889ab6bb28287ea8e7395827",
    },
    "2d_jwl": {
        "0.orig/p": "2d79168ad18352e56f4a0595586ee1afc540ed79c48e1e16447250a10ee131ce",
        "0.orig/U": "8fccb697d7675ad0fca6eca440385b24cc441fd68652bd3d929482ca2d4b18c3",
        "constant/phaseProperties": "dbf7b7804ac42676cee9253af6196a51d8188e03995bc69e46a4a036f0a20ba6",
        "constant/dynamicMeshDict": "e50bc10470d0e9fff7e9babfb9704fb49e05dce0f27deb6dbe3b34fcef48ddb3",
        "system/fvSchemes": "f2d71c12dbf12edf5698f100a76c6d8e58af7e967cd88131a2cdf4f08ccde301",
        "system/fvSolution": "9b668875bd2564460a628351ee14bba161f93c03fa6e7816d5855223d7e1f5c4",
    },
    "2d_ig": {
        "constant/phaseProperties": "3b60dff9e51b0922cbc21f738126b4dde539b5566df4af18d1b8db7315b96e19",
        "system/fvSchemes": "34d172a47185b1bb53d9130d1d8963693925492ac445e16287f63dddb7b8e0a4",
        "0.orig/p": "2d79168ad18352e56f4a0595586ee1afc540ed79c48e1e16447250a10ee131ce",
    },
    "2d_dyn": {
        "constant/phaseProperties": "15dd3367d6b9e169876ce4e6c7b024e5adcca2ca985fafa1ba3d3e7ffe1c05bd",
        "constant/dynamicMeshDict": "771382b7fb70489040c8401de8d8e5815633c070872e86b2d6ef609ed076e957",
        "system/fvSchemes": "f2d71c12dbf12edf5698f100a76c6d8e58af7e967cd88131a2cdf4f08ccde301",
    },
    "2d_slip": {
        "0.orig/p": "2d8e308c426ac3ce6f68decf96d4e0b74b262ff753a1ba179a3f1b737b3e211f",
        "0.orig/U": "2a733ff6dee738f1a40018085c58dfa4c0bbeb8c1b238ee3513a1dc5cdc0e3f0",
        "constant/phaseProperties": "020a2480855d997340eb98c5a97d24b1f911fe8a5d9209138bec32a4d8d8ff63",
    },
    "3d_amr": {
        "ggui_probes.json": "9f931141fb2ebe7c7734e9c9507e8db23b177ca61fd18e9bbfcdda26a07eee2b",
        "constant/phaseProperties": "a9a69ac195daf55b2092b3b780b15868aa3de2322e040339cc4136721d746361",
        "constant/dynamicMeshDict": "365c15e30e42365283ec787c9b8fd6b0e9b283f147594243b93781ad33878794",
        "system/fvSchemes": "5c276a825b9ec59d56ee376ff0eaae62cad6800189b24be89724d8055732b760",
        "system/fvSolution": "e43484c66f017eaddee4647d78c025312c61ebd3661d70ae67ff1aa1a41853ee",
        "0.orig/p": "2bccf5a960cff39c12d39360c899f9afc9d681dfb4936edef912020b9ca2017b",
        "0.orig/U": "f611d127481f5c95aa19672fcb10e462c92a6d7918e5722acf59b108a7b0d978",
        "0.orig/rho.air": "76e5c40de6627321ae9e15a5c62d0bc0158f2cd171e50a009127b8387b365c1d",
    },
    "3d_fixed_probes": {
        "0.orig/p": "56135f863ff0a7c6e0c77bf2545f6d4db6ba81d6a94019ee53e1cf6da72e5259",
        "constant/phaseProperties": "f539eb6f4cea333ba26537b54cd38d5d25007b1c9abfdac86aaf9e7239234431",
        "constant/dynamicMeshDict": "e50bc10470d0e9fff7e9babfb9704fb49e05dce0f27deb6dbe3b34fcef48ddb3",
        "system/fvSchemes": "5c276a825b9ec59d56ee376ff0eaae62cad6800189b24be89724d8055732b760",
    },
    "3d_custom": {
        "constant/phaseProperties": "a06adff78da192002275d2b864934d288dfce3086f3612385cac2abf811cee0f",
        "0.orig/rho.air": "76e5c40de6627321ae9e15a5c62d0bc0158f2cd171e50a009127b8387b365c1d",
    },
    "3d_reflect": {
        "0.orig/p": "293f6fa57cc85f98eb4ceb74432284818b6c13184bcb02560a706e2d5efed8f6",
        "0.orig/U": "82b75c09cd094a08e5266f58ae23a87e5d95bd82f3d98909509d1bcb8b36e714",
        "constant/phaseProperties": "f539eb6f4cea333ba26537b54cd38d5d25007b1c9abfdac86aaf9e7239234431",
    },
}


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        digest.update(handle.read())
    return digest.hexdigest()


class DomainEquivalenceTests(unittest.TestCase):
    def test_rewired_dictionaries_match_the_pre_split_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            cases = {}
            one = Generator1D(root)
            cases["1d_terminate"] = one.generate("a", _inputs(BOUNDARY_1D_TERMINATE), _rec())
            cases["1d_reflect"] = one.generate("b", _inputs(BOUNDARY_1D_REFLECT), _rec())
            cases["1d_ig"] = one.generate(
                "c",
                replace(
                    _inputs(BOUNDARY_1D_TERMINATE),
                    source_model=SOURCE_MODEL_IG,
                    material_name="TNT",
                    rho_charge=1630.0,
                    energy_j_per_kg=4.29e6,
                    cell_size=0.001,
                ),
                _rec(),
            )
            cases["1d_gauges"] = one.generate(
                "d",
                replace(
                    _inputs(BOUNDARY_1D_TERMINATE),
                    gauge_locations=((0.2, "g1"), (0.5, "g2")),
                    probe_fields=("p", "impulse", "alpha.c4"),
                    enable_impulse=True,
                    n_probes=4,
                ),
                _rec(),
            )
            two = Generator2D(root)
            cases["2d_jwl"] = two.generate(
                "e",
                CaseInputs2D(
                    material_name="TNT",
                    rho_charge=1630.0,
                    energy_j_per_kg=4.29e6,
                    mass_kg=1.0,
                    cell_size=0.01,
                    mesh_mode="Fixed Mesh",
                    probes=(ProbePoint2D("P1", 0.2, 0.7), ProbePoint2D("P2", 0.4, 0.3)),
                    bottom_boundary="Reflecting slip wall",
                    outer_boundary="Open",
                    top_boundary="Open",
                    enable_impulse=True,
                ),
            )
            cases["2d_ig"] = two.generate(
                "f",
                replace(
                    CaseInputs2D(),
                    source_model=SOURCE_MODEL_IG,
                    mesh_mode="Fixed Mesh",
                    cell_size=0.01,
                    radius=0.30,
                    height=0.30,
                    height_of_burst=0.15,
                    mass_kg=1.0,
                    rho_charge=1630.0,
                    energy_j_per_kg=4.29e6,
                    probes=(ProbePoint2D("P1", 0.05, 0.1),),
                ),
            )
            cases["2d_dyn"] = two.generate(
                "g",
                CaseInputs2D(
                    mesh_mode="Dynamic Mesh (AMR)",
                    rho_charge=1630.0,
                    material_name="TNT",
                    cell_size=0.05,
                ),
            )
            cases["2d_slip"] = two.generate(
                "h",
                CaseInputs2D(
                    mesh_mode="Fixed Mesh",
                    material_name="C4",
                    rho_charge=1601.0,
                    energy_j_per_kg=4.52e6,
                    bottom_boundary="Reflecting slip wall",
                    outer_boundary="Reflecting slip wall",
                    top_boundary="Reflecting slip wall",
                    cell_size=0.01,
                ),
            )
            three = Generator3D(root)
            cases["3d_amr"] = three.generate(
                "i",
                _minimal(
                    probe_points=((0.1, 0.2, 0.3), (1.0, 0.0, 2.0)),
                    probe_fields=("impulse",),
                    enable_dyn_refine=True,
                ),
            )
            fixed = dict(
                cell_size=0.05,
                enable_dyn_refine=False,
                charge_seed_mode="Off",
                charge_outer_refine_enable=False,
            )
            cases["3d_fixed_probes"] = three.generate(
                "j",
                _minimal(
                    probe_points=((0.1, 0.2, 1.5),),
                    probe_fields=("p", "U"),
                    boundaries={"minX": "Reflecting", "maxZ": "Transmitting"},
                    **fixed,
                ),
            )
            cases["3d_custom"] = three.generate(
                "k",
                _minimal(
                    material_name="Custom",
                    rho_charge=1600.0,
                    energy_j_per_kg=4.5e6,
                    material_props={
                        "rho": 1600.0,
                        "energy": 4.5e6,
                        "A": 300.0e9,
                        "B": 3.0e9,
                        "R1": 4.0,
                        "R2": 1.0,
                        "omega": 0.30,
                        "E0": 9.0e9,
                    },
                    thermo_model=None,
                    eos_model=None,
                    activation_model_ui=None,
                    **fixed,
                ),
            )
            cases["3d_reflect"] = three.generate(
                "m",
                _minimal(
                    boundaries={
                        "minX": "Reflecting",
                        "maxX": "Reflecting",
                        "minY": "Transmitting",
                        "maxY": "Reflecting",
                        "minZ": "Reflecting",
                        "maxZ": "Transmitting",
                    },
                    probe_points=(),
                    **fixed,
                ),
            )
            for name, expected in _EXPECTED.items():
                for rel, digest in expected.items():
                    path = os.path.join(cases[name], rel)
                    self.assertTrue(os.path.isfile(path), rel)
                    self.assertEqual(_sha256(path), digest, f"{name} {rel}")


if __name__ == "__main__":
    unittest.main()
