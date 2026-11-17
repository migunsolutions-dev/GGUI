#!/bin/bash
set -e
BF=/home/naor/OpenFOAM/naor-9/run/blastfoam
OUT=/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch/blastfoam_src
mkdir -p "$OUT"
cp \
  "$BF/src/thermodynamicModels/specie/equationOfStates/equationOfStates/BirchMurnaghan3/BirchMurnaghan3I.H" \
  "$BF/src/thermodynamicModels/specie/equationOfStates/equationOfStates/BirchMurnaghan3/BirchMurnaghan3.H" \
  "$BF/src/thermodynamicModels/specie/equationOfStates/MGEquationOfStates/JWL/JWLI.H" \
  "$BF/src/thermodynamicModels/specie/equationOfStates/MGEquationOfStates/JWL/JWL.H" \
  "$BF/src/thermodynamicModels/specie/thermoModels/eConst/eConstBlastThermoI.H" \
  "$BF/src/thermodynamicModels/specie/thermoModels/eConst/eConstBlastThermo.H" \
  "$BF/src/thermodynamicModels/specie/thermoModels/ePolynomial/ePolynomialBlastThermoI.H" \
  "$BF/src/thermodynamicModels/derived/detonatingFluidBlastThermo/detonatingFluidBlastThermo.C" \
  "$BF/src/thermodynamicModels/derived/detonatingFluidBlastThermo/detonatingFluidBlastThermo.H" \
  "$BF/src/thermodynamicModels/basic/blendedBlastThermo/blendedBlastThermo.C" \
  "$OUT/"
# tutorials E0
echo '=== tutorial E0 ==='
grep -R --include='*phaseProperties*' -n 'E0\|e0 ' "$BF/tutorials" "$BF/validation" 2>/dev/null | head -80
echo '=== initializeEnergy defs ==='
grep -Rn --include='*.C' --include='*.H' 'initializeEnergy\|ESource' \
  "$BF/src/thermodynamicModels/derived/detonatingFluidBlastThermo" \
  "$BF/src/thermodynamicModels/basic" \
  "$BF/src/thermodynamicModels/derived/twoPhaseFluidBlastThermo" \
  | grep -v lnInclude | head -60
