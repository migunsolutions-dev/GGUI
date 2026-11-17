#!/bin/bash
set -e
BF=/home/naor/OpenFOAM/naor-9/run/blastfoam
OUT=/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch/blastfoam_src
mkdir -p "$OUT"
cp \
  "$BF/src/thermodynamicModels/activationModels/activationModel/activationModel.C" \
  "$BF/src/thermodynamicModels/activationModels/activationModel/activationModel.H" \
  "$BF/src/thermodynamicModels/activationModels/none/noneActivation.C" \
  "$BF/src/thermodynamicModels/activationModels/none/noneActivation.H" \
  "$BF/src/thermodynamicModels/activationModels/pressureBased/pressureBasedActivation.C" \
  "$BF/src/thermodynamicModels/activationModels/pressureBased/pressureBasedActivation.H" \
  "$BF/src/thermodynamicModels/activationModels/programmedIgnition/programmedIgnitionActivation.C" \
  "$OUT/"
find "$BF/src" \( -iname '*BirchMurnaghan*' -o -iname '*JWL*' -o -iname '*eConst*' -o -iname '*ePolynomial*' \) ! -path '*/Make/*' ! -path '*/lnInclude/*'
echo '=== ESource / initializeEnergy / detonating ==='
grep -RIl --include='*.C' --include='*.H' -E 'ESource|initializeEnergy|detonating' "$BF/src/thermodynamicModels" | grep -v Make | grep -v lnInclude | head -80
