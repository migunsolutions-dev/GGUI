#!/bin/bash
# Phase C: blockMesh + setFields + short blastFoam sanity for the generated IG case.
set -eo pipefail
CASE="${1:-/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch/phase_c_ig/tnt_1kg_ig}"
cd "$CASE"
echo "CASE=$CASE"
set +e
source /opt/openfoam9/etc/bashrc
source /home/naor/OpenFOAM/naor-9/run/blastfoam/etc/bashrc
set -e
export PATH="$HOME/OpenFOAM/naor-9/platforms/linux64GccDPInt32Opt/bin:$PATH"
command -v blastFoam
command -v blockMesh
command -v setFields
if [ -d 0.orig ]; then
  rm -rf 0
  cp -r 0.orig 0
fi
blockMesh > log.blockMesh 2>&1
echo "blockMesh EXIT:$?"
setFields > log.setFields 2>&1
echo "setFields EXIT:$?"
# Reconcile dumps: keep 0/ after setFields before the solver overwrites it.
rm -rf 0.setFields
cp -a 0 0.setFields
postProcess -func writeCellVolumes > log.writeCellVolumes 2>&1 || true
if [ -f ./check_ig_source.sh ]; then
  sed -i 's/\r$//' ./check_ig_source.sh
  bash ./check_ig_source.sh
  echo "check_ig_source EXIT:$?"
fi
blastFoam > log.blastFoam 2>&1
echo "blastFoam EXIT:$?"
echo "=== thermo / flux / first errors ==="
grep -E "Selecting thermodynamics|Selecting flux|singlePhase|alpha.c4|FOAM FATAL|Negative|min\\(T\\)|min\\(p\\)" log.blastFoam | head -n 40
echo "=== last 30 ==="
tail -n 30 log.blastFoam
