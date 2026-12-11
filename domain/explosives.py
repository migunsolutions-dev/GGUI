"""Historical phaseProperties explosive blocks.

Each dimension keeps its own formatter. 1D and 2D write JWL A and B with the
precision that dimension already used (1D default formatting of the supplied
coefficient dict, 2D ``.12g``). 3D writes A and B with ``.4g``. All three
write the same reactant ``Esref`` (``Cv*Tstd - BirchMurnaghan3::E(rho0)``,
formatted with ``.12g``). Birch–Murnaghan dictionary tokens are one table so
a later change has a single edit site. This module does not retune them.

1D does not call ``jwl_parameters``. The 1D generator writes the caller-supplied
coefficient dict, including when ``material_name`` is blank. 2D and 3D call
``jwl_parameters`` and ``v2_activation``, which is what those generators did.
"""

from __future__ import annotations

from typing import Any, Mapping, NamedTuple, Optional, Sequence, Tuple

from bm3_reactant_energy import reactant_esref
import jwl_activation_energy as jwl_act
from material_catalog import jwl_parameters


class BirchMurnaghanConstants(NamedTuple):
    """Exact reactant tokens shared by the 1D, 2D, and 3D dictionaries.

    The fields are the historical spellings, not a general float format.
    ``8.04e9`` must stay ``8.04e9``; formatting the float with ``.12g`` would
    write ``8040000000``.
    """

    gamma: str
    p_ref: str
    k0: str
    k0_prime: str
    reactant_cv: str
    reactant_hf: str
    mol_weight: str


BIRCH_MURNAGHAN = BirchMurnaghanConstants(
    gamma="0.25",
    p_ref="101298",
    k0="8.04e9",
    k0_prime="7.97",
    reactant_cv="1400",
    reactant_hf="0.0",
    mol_weight="55.0",
)


def _bm_eos(rho_text: str) -> str:
    bm = BIRCH_MURNAGHAN
    return (
        f"equationOfState {{ rho0 {rho_text}; Gamma {bm.gamma}; "
        f"pRef {bm.p_ref}; K0 {bm.k0}; K0Prime {bm.k0_prime}; }}"
    )


def _reactant_header(rho_text: str, thermodynamics: str) -> list:
    bm = BIRCH_MURNAGHAN
    return [
        "    reactants",
        "    {",
        "        thermoType { transport const; thermo eConst; equationOfState BirchMurnaghan3; }",
        f"        {_bm_eos(rho_text)}",
        f"        specie {{ molWeight {bm.mol_weight}; }}",
        "        transport { mu 0; Pr 1; }",
        f"        {thermodynamics}",
        "    }",
    ]


def _air_block(*, residual_split: bool, thermo_type: str = "eConst") -> list:
    residual = (
        ["    residualRho 1e-6;", "    residualAlpha 1e-6;"]
        if residual_split
        else ["    residualRho 1e-6; residualAlpha 1e-6;"]
    )
    return [
        "air",
        "{",
        "    type basic;",
        f"    thermoType {{ transport const; thermo {thermo_type}; equationOfState idealGas; }}",
        "    equationOfState { gamma 1.4; }",
        "    specie { molWeight 28.97; }",
        "    transport { mu 0; Pr 1; }",
        f"    thermodynamics {{ type {thermo_type}; Cv 718; Hf 0; }}",
        *residual,
        "}",
        "",
    ]


def jwl_eos_1d(
    mat_props: Mapping[str, Any],
    energy: float,
    rho0: float,
    ignition_point: Sequence[float],
    ignition_radius: float,
    material_name: str = "",
) -> str:
    """1D ``phaseProperties`` body, including reactant ``Esref``.

    A, B, R1, R2, and omega keep the default formatting of ``mat_props``.
    ``rho0`` and ``E0`` keep ``.12g``. Trailing spaces on the products
    ``equationOfState`` and initiation lines are part of the historical text.
    ``Esref`` uses the same ``.12g`` value as 2D and 3D.
    """
    act = jwl_act.v2_activation(
        energy, rho0, material_name=material_name, dimension="1D"
    )
    esref = reactant_esref(float(rho0))
    ign_str = (
        f"({ignition_point[0]:.10g} {ignition_point[1]:.10g} {ignition_point[2]:.10g})"
    )
    rho = f"{rho0:.12g}"
    bm = BIRCH_MURNAGHAN
    lines = [
        "",
        "phases (c4 air);",
        "c4",
        "{",
        "    type detonating;",
        *_reactant_header(
            rho,
            f"thermodynamics {{ Cv {bm.reactant_cv}; Hf {bm.reactant_hf}; Esref {esref:.12g}; }}",
        ),
        "    products",
        "    {",
        "        thermoType { transport const; thermo ePolynomial; equationOfState JWL; }",
        "        equationOfState ",
        "        { ",
        f"            rho0 {rho}; ",
        f"            A {mat_props['A']}; B {mat_props['B']}; ",
        f"            R1 {mat_props['R1']}; R2 {mat_props['R2']}; omega {mat_props['omega']}; ",
        "        }",
        f"        specie {{ molWeight {bm.mol_weight}; }}",
        "        transport { mu 0; Pr 1; }",
        "        thermodynamics { CvCoeffs<8> (413.15 2.1538 0 0 0 0 0 0); Sf 0.0; Hf 0.0; }",
        "    }",
        "    activationModel pressureBased;",
        "    initiation",
        "    {",
        f"        E0 {act.E0_pa:.12g}; ",
        "        I 4.0e6; a 0.0367; b 0.667; x 7.0; maxLambdaI 0.022;",
        "        G1 1.4997e-7; c 0.667; d 0.33; y 2.0; minLambda1 0.022;",
        "        G2 0.0; e 0.667; f 0.667; z 3.0; minLambda2 0.022;",
        "        pMin 1000; ",
        "        useCOM no; ",
        f"        points ({ign_str}); ",
        f"        radius {ignition_radius:.10g}; ",
        "        vDet 7850;",
        "    }",
        "    residualRho 1e-6; residualAlpha 1e-6;",
        "}",
        *_air_block(residual_split=False),
    ]
    return "\n".join(lines)


def jwl_eos_2d(
    *,
    material_name: str,
    material_props: Optional[Mapping[str, Any]],
    rho_charge: float,
    energy_j_per_kg: float,
    p_atm: float,
    remap: bool,
    point_y: float,
    cell_size: float,
    dyn_refine_max: int,
) -> str:
    """2D ``phaseProperties`` body. JWL A and B use ``.12g``, plus reactant ``Esref``.

    A wedge centre of mass is off the axis, so ``useCOM`` stays ``no``. The
    detonation point stays on the axis.
    """
    coeffs = jwl_parameters(material_name, material_props)
    cv = coeffs["CvCoeffs"]
    act = jwl_act.v2_activation(
        float(energy_j_per_kg),
        float(rho_charge),
        material_name=str(material_name or ""),
        dimension="2D",
    )
    esref = reactant_esref(float(rho_charge))
    rho = f"{rho_charge:.12g}"
    radius = max(0.01, 3.0 * cell_size / (2 ** max(0, dyn_refine_max)))
    activation = "none" if remap else "pressureBased"
    bm = BIRCH_MURNAGHAN
    lines = [
        "",
        "phases (c4 air);",
        "c4",
        "{",
        "    type detonating;",
        *_reactant_header(
            rho,
            f"thermodynamics {{ Cv {bm.reactant_cv}; Hf {bm.reactant_hf}; Esref {esref:.12g}; }}",
        ),
        "    products",
        "    {",
        "        thermoType { transport const; thermo ePolynomial; equationOfState JWL; }",
        (
            f"        equationOfState {{ rho0 {rho}; A {coeffs['A']:.12g}; "
            f"B {coeffs['B']:.12g}; R1 {coeffs['R1']}; R2 {coeffs['R2']}; "
            f"omega {coeffs['omega']}; }}"
        ),
        f"        specie {{ molWeight {bm.mol_weight}; }}",
        "        transport { mu 0; Pr 1; }",
        (
            f"        thermodynamics {{ CvCoeffs<8> ({cv[0]} {cv[1]} 0 0 0 0 0 0); "
            "Sf 0.0; Hf 0.0; }"
        ),
        "    }",
        f"    activationModel {activation};",
        "    initiation",
        "    {",
        f"        E0 {act.E0_pa:.12g};",
        "        I 4.0e6; a 0.0367; b 0.667; x 7.0; maxLambdaI 0.022;",
        "        G1 1.4997e-7; c 0.667; d 0.33; y 2.0; minLambda1 0.022;",
        "        G2 0.0; e 0.667; f 0.667; z 3.0; minLambda2 0.022;",
        f"        pMin {p_atm:.12g};",
        "        useCOM no;",
        f"        points ((0 {point_y:.12g} 0));",
        f"        radius {radius:.12g};",
        "        vDet 7850;",
        "    }",
        "    residualRho 1e-6;",
        "    residualAlpha 1e-6;",
        "}",
        *_air_block(residual_split=True),
    ]
    return "\n".join(lines)


def jwl_eos_3d(
    *,
    material_name: str,
    material_props: Optional[Mapping[str, Any]],
    rho_charge: float,
    energy_j_per_kg: float,
    p_atm: float,
    remap_enabled: bool,
    use_com: bool,
    point: Tuple[float, float, float],
    ign_radius: float,
    thermo_model: Optional[str] = None,
    eos_model: Optional[str] = None,
    activation_model_ui: Optional[str] = None,
    thermo_model_air: Optional[str] = None,
) -> str:
    """3D ``phaseProperties`` body. JWL A and B use ``.4g``, plus reactant ``Esref``.

    Product thermo, EOS, and activation names still come from the case inputs.
    ``rho0`` and ``pMin`` keep default formatting, not ``.12g``.
    ``Esref`` uses the same ``.12g`` value as 1D and 2D.
    """
    coeffs = jwl_parameters(material_name, material_props)
    esref = reactant_esref(float(rho_charge))
    cv_coeffs = coeffs.get("CvCoeffs", (413.15, 2.1538))
    act = jwl_act.v2_activation(
        float(energy_j_per_kg),
        float(rho_charge),
        material_name=str(material_name or ""),
        dimension="3D",
    )
    eos = (
        f"equationOfState {{ rho0 {rho_charge}; A {coeffs['A']:.4g}; "
        f"B {coeffs['B']:.4g}; R1 {coeffs['R1']}; R2 {coeffs['R2']}; "
        f"omega {coeffs['omega']}; }}"
    )
    thermo = (
        f"thermodynamics {{ CvCoeffs<8> ({cv_coeffs[0]} {cv_coeffs[1]} 0 0 0 0 0 0); "
        "Sf 0.0; Hf 0.0; }"
    )
    product_thermo = thermo_model or "ePolynomial"
    product_eos = eos_model or "JWL"
    activation = "none" if remap_enabled else (activation_model_ui or "pressureBased")
    air_thermo = thermo_model_air or "eConst"
    if use_com:
        initiation = [
            "        useCOM yes;",
            f"        radius {ign_radius:.6g};",
            "        vDet 7850;",
        ]
    else:
        ox, oy, oz = point
        initiation = [
            "        useCOM no;",
            f"        points (({ox:.6g} {oy:.6g} {oz:.6g}));",
            f"        radius {ign_radius:.6g};",
            "        vDet 7850;",
        ]
    bm = BIRCH_MURNAGHAN
    lines = [
        "",
        "phases (c4 air);",
        "c4",
        "{",
        "    type detonating;",
        *_reactant_header(
            f"{rho_charge}",
            f"thermodynamics {{ Cv {bm.reactant_cv}; Hf {bm.reactant_hf}; Esref {esref:.12g}; }}",
        ),
        "    products",
        "    {",
        (
            f"        thermoType {{ transport const; thermo {product_thermo}; "
            f"equationOfState {product_eos}; }}"
        ),
        f"        {eos}",
        f"        specie {{ molWeight {bm.mol_weight}; }}",
        "        transport { mu 0; Pr 1; }",
        f"        {thermo}",
        "    }",
        f"    activationModel {activation};",
        "    initiation",
        "    {",
        (
            f"        E0 {act.E0_pa:.12g}; I 4.0e6; a 0.0367; b 0.667; x 7.0; "
            "maxLambdaI 0.022;"
        ),
        "        G1 1.4997e-7; c 0.667; d 0.33; y 2.0; minLambda1 0.022;",
        "        G2 0.0; e 0.667; f 0.667; z 3.0; minLambda2 0.022;",
        f"        pMin {p_atm};",
        *initiation,
        "    }",
        "    residualRho 1e-6; residualAlpha 1e-6;",
        "}",
        *_air_block(residual_split=False, thermo_type=air_thermo),
    ]
    return "\n".join(lines)
