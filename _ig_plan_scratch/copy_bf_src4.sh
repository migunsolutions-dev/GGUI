#!/bin/bash
set -e
BF=/home/naor/OpenFOAM/naor-9/run/blastfoam
echo '=== ESource in solvers/systems ==='
grep -Rn --include='*.C' --include='*.H' 'ESource' "$BF/src" | grep -v Make | grep -v lnInclude | grep -v activationModels | grep -v afterburn | grep -v detonating | grep -v Thermo.H | head -40
echo '=== cellx ==='
grep -Rn --include='*.H' 'cellx(' "$BF/src/thermodynamicModels" | grep -v Make | grep -v lnInclude | head -20
echo '=== lambda_ init ==='
sed -n '230,250p' "$BF/src/thermodynamicModels/activationModels/activationModel/activationModel.C"
