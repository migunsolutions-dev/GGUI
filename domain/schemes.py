"""Historical fvSchemes and fvSolution bodies, one per (dimension, source model).

The strings are a frozen record of what each generator wrote. Whitespace is
part of that record: 1D keeps the extra spaces after ``fluxScheme``, 2D keeps
``Euler``, and 3D keeps ``Kurganov`` / ``RK2SSP 3`` / ``quadraticMUSCL Minmod``
/ ``Riemann``. There is no 3D ideal-gas scheme.
"""

from __future__ import annotations

from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL, normalize_source_model

_FV_SOLUTION_1D = """
solvers { "(rho|rhoU|rhoE|alpha|.*)" { solver diagonal; } p { solver PCG; preconditioner DIC; tolerance 1e-5; relTol 0.05; } }
PIMPLE { nCorrectors 3; nNonOrthogonalCorrectors 0; }
"""

_FV_SOLUTION_2D = """
solvers
{
    "(rho|rhoU|rhoE|alpha|.*)" { solver diagonal; }
    p { solver PCG; preconditioner DIC; tolerance 1e-5; relTol 0.05; }
}
PIMPLE { nCorrectors 3; nNonOrthogonalCorrectors 0; }
"""

_FV_SOLUTION_3D = """
solvers { "(rho|rhoU|rhoE|alpha|.*)" { solver diagonal; } }
"""

_FV_SCHEMES_1D_IG = """
fluxScheme      Tadmor;
ddtSchemes      { default Euler; timeIntegrator RK2SSP; }
gradSchemes     { default cellMDLimited leastSquares 1.0; }
divSchemes      { default none; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; "reconstruct(rho)" vanLeer; "reconstruct(U)" vanLeer; "reconstruct(e)" vanLeer; "reconstruct(p)" vanLeer; "reconstruct(T)" vanLeer; "reconstruct(speedOfSound)" vanLeer; }
snGradSchemes   { default corrected; }
"""

_FV_SCHEMES_1D_JWL = """
fluxScheme      Tadmor;
ddtSchemes      { default Euler; timeIntegrator RK2SSP; }
gradSchemes     { default cellMDLimited leastSquares 1.0; }
divSchemes      { default none; div(alphaRhoPhi.c4,lambda.c4) Gauss linear; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; "reconstruct(alpha.c4)" vanLeer; "reconstruct(rho)" vanLeer; "reconstruct(U)" vanLeer; "reconstruct(e)" vanLeer; "reconstruct(p)" vanLeer; "reconstruct(T)" vanLeer; "reconstruct(speedOfSound)" vanLeer; }
snGradSchemes   { default corrected; }
"""

_FV_SCHEMES_2D_IG = """
fluxScheme Tadmor;
ddtSchemes { default Euler; timeIntegrator Euler; }
gradSchemes { default cellMDLimited leastSquares 1.0; }
divSchemes { default none; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes
{
    default linear;
    "reconstruct(rho)" vanLeer;
    "reconstruct(U)" vanLeer;
    "reconstruct(e)" vanLeer;
    "reconstruct(p)" vanLeer;
    "reconstruct(T)" vanLeer;
    "reconstruct(speedOfSound)" vanLeer;
}
snGradSchemes { default corrected; }
"""

_FV_SCHEMES_2D_JWL = """
fluxScheme Tadmor;
ddtSchemes { default Euler; timeIntegrator Euler; }
gradSchemes { default cellMDLimited leastSquares 1.0; }
divSchemes { default none; div(alphaRhoPhi.c4,lambda.c4) Gauss linear; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes
{
    default linear;
    "reconstruct(alpha.c4)" vanLeer;
    "reconstruct(rho)" vanLeer;
    "reconstruct(U)" vanLeer;
    "reconstruct(e)" vanLeer;
    "reconstruct(p)" vanLeer;
    "reconstruct(T)" vanLeer;
    "reconstruct(speedOfSound)" vanLeer;
}
snGradSchemes { default corrected; }
"""

_FV_SCHEMES_3D_JWL = """
fluxScheme Kurganov;
ddtSchemes { default Euler; timeIntegrator RK2SSP 3; }
gradSchemes { default cellMDLimited leastSquares 1.0; }
divSchemes { default none; div(alphaRhoPhi.c4,lambda.c4) Riemann; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; reconstruct(alpha) quadraticMUSCL Minmod; reconstruct(rho) quadraticMUSCL Minmod; reconstruct(U) quadraticMUSCL Minmod; reconstruct(e) quadraticMUSCL Minmod; reconstruct(p) quadraticMUSCL Minmod; reconstruct(speedOfSound) quadraticMUSCL Minmod; reconstruct(lambda.c4) quadraticMUSCL Minmod; }
snGradSchemes { default corrected; }
"""

_SCHEMES = {
    ("1D", SOURCE_MODEL_IG): _FV_SCHEMES_1D_IG,
    ("1D", SOURCE_MODEL_JWL): _FV_SCHEMES_1D_JWL,
    ("2D", SOURCE_MODEL_IG): _FV_SCHEMES_2D_IG,
    ("2D", SOURCE_MODEL_JWL): _FV_SCHEMES_2D_JWL,
    ("3D", SOURCE_MODEL_JWL): _FV_SCHEMES_3D_JWL,
}

_SOLUTIONS = {
    "1D": _FV_SOLUTION_1D,
    "2D": _FV_SOLUTION_2D,
    "3D": _FV_SOLUTION_3D,
}


def _key(dimension: str, source_model: str) -> tuple:
    dim = str(dimension).strip().upper()
    if dim not in _SOLUTIONS:
        raise ValueError(f"Unknown scheme dimension {dimension!r}")
    model = normalize_source_model(source_model)
    if dim == "3D" and model != SOURCE_MODEL_JWL:
        raise ValueError("3D has no ideal-gas fvSchemes or fvSolution path")
    return dim, model


def fv_schemes_body(dimension: str, source_model: str) -> str:
    """fvSchemes dictionary body, including the historical leading newline."""
    dim, model = _key(dimension, source_model)
    return _SCHEMES[(dim, model)]


def fv_solution_body(dimension: str, source_model: str) -> str:
    """fvSolution dictionary body, including the historical leading newline.

    1D and 2D share a PIMPLE pressure solver. 3D is the diagonal solver only.
    The source model selects the scheme table but does not change fvSolution
    inside one dimension.
    """
    dim, _model = _key(dimension, source_model)
    return _SOLUTIONS[dim]
