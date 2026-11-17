#!/bin/bash
# Phase D 1D runner. One case directory argument. Does not retune physics.
set -eo pipefail
CASE="${1:?case directory required}"
cd "$CASE"
echo "===== PHASE D $CASE ====="
set +e
source /opt/openfoam9/etc/bashrc
source /home/naor/OpenFOAM/naor-9/run/blastfoam/etc/bashrc
set -e
export PATH="$HOME/OpenFOAM/naor-9/platforms/linux64GccDPInt32Opt/bin:$PATH"
command -v blastFoam
if [ -d 0.orig ]; then
  rm -rf 0
  cp -r 0.orig 0
fi
t0=$(date +%s)
blockMesh > log.blockMesh 2>&1
echo "blockMesh_EXIT:$?"
if [ -f 0/rho ] && [ ! -f 0/alpha.c4 ]; then
  setFields > log.setFields 2>&1
  echo "setFields_EXIT:$?"
  if [ -f ./check_ig_source.sh ]; then
    sed -i 's/\r$//' ./check_ig_source.sh
    bash ./check_ig_source.sh
    echo "check_ig_source_EXIT:$?"
  fi
else
  setFields > log.setFields 2>&1
  echo "setFields_EXIT:$?"
  if [ -f ./check_alpha_c4.sh ]; then
    sed -i 's/\r$//' ./check_alpha_c4.sh
    bash ./check_alpha_c4.sh
    echo "check_alpha_c4_EXIT:$?"
  fi
fi
blastFoam > log.blastFoam 2>&1
echo "blastFoam_EXIT:$?"
t1=$(date +%s)
echo "ELAPSED_SEC $((t1 - t0))" | tee log.walltime
grep -E "Selecting thermodynamics|Selecting flux|FOAM FATAL|Negative temperature|Negative pressure" log.blastFoam | head -n 20 || true
tail -n 15 log.blastFoam || true
