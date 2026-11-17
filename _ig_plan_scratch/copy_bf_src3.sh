#!/bin/bash
set -e
BF=/home/naor/OpenFOAM/naor-9/run/blastfoam
OUT=/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch/blastfoam_src
cp \
  "$BF/src/thermodynamicModels/specie/equationOfStates/MGEquationOfStates/JWL/JWL.C" \
  "$BF/src/thermodynamicModels/specie/thermoModels/thermoModel/thermoModelI.H" \
  "$BF/src/thermodynamicModels/specie/thermoModels/thermoModel/thermoModel.H" \
  "$BF/src/thermodynamicModels/activationModels/activationModel/activationModel.C" \
  "$OUT/"
# tutorial C4/TNT blocks
for f in \
  "$BF/tutorials/blastFoam/building3DWorkshop/constant/phaseProperties" \
  "$BF/tutorials/blastFoam/axisymmetricCharge/constant/phaseProperties" \
  "$BF/validation/blastFoam/KingeryBulmash/KingeryBulmash_wedge/constant/phaseProperties" \
  "$BF/tutorials/blastFoam/twoChargeDetonation/constant/phaseProperties"
do
  echo "===== $f ====="
  grep -n -E 'rho0|E0|e0 |omega|A |B |R1|R2|activation|Cv |equationOfState' "$f" | head -40
done
echo '=== initializeEnergy in thermoModel ==='
grep -n 'initializeEnergy' "$OUT/thermoModelI.H" "$OUT/thermoModel.H"
echo '=== JWL ctor e0 ==='
grep -n 'e0' "$OUT/JWL.C"
