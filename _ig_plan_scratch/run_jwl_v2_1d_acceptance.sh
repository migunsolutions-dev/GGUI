#!/bin/bash
# Isolated Legacy-vs-V2 1D JWL pair. Same mesh/CFL/atmosphere; only initiation E0 differs.
set -eo pipefail
ROOT="${1:-/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch/jwl_v2_1d_acceptance}"
run_one() {
  local CASE="$1"
  local NAME="$2"
  echo "===== $NAME $CASE ====="
  cd "$CASE"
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
  local t0 t1
  t0=$(date +%s)
  blockMesh > log.blockMesh 2>&1
  echo "blockMesh_EXIT:$?"
  setFields > log.setFields 2>&1
  echo "setFields_EXIT:$?"
  if [ -f ./check_alpha_c4.sh ]; then
    sed -i 's/\r$//' ./check_alpha_c4.sh
    bash ./check_alpha_c4.sh
    echo "check_alpha_c4_EXIT:$?"
  fi
  blastFoam > log.blastFoam 2>&1
  echo "blastFoam_EXIT:$?"
  t1=$(date +%s)
  echo "ELAPSED_SEC $((t1 - t0))" | tee log.walltime
  echo "=== $NAME thermo / fatal / last ==="
  grep -E "Selecting thermodynamics|Selecting flux|FOAM FATAL|Negative|min\\(T\\)|min\\(p\\)" log.blastFoam | head -n 40 || true
  tail -n 20 log.blastFoam || true
}
run_one "$ROOT/tnt_1kg_jwl_v2" "V2"
run_one "$ROOT/tnt_1kg_jwl_legacy" "LEGACY"
echo "BOTH_DONE"
