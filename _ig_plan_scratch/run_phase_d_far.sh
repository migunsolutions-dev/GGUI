#!/bin/bash
set -eo pipefail
ROOT="/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch"
sed -i 's/\r$//' "$ROOT/run_phase_d_1d.sh"
run() {
  local CASE="$1"
  if [ -f "$CASE/log.blastFoam" ] && grep -q '^End$' "$CASE/log.blastFoam"; then
    echo "SKIP_DONE $CASE"
    return 0
  fi
  bash "$ROOT/run_phase_d_1d.sh" "$CASE"
}
run "$ROOT/phase_d/matrix/far/tnt_1kg_ig_far"
run "$ROOT/phase_d/matrix/far/tnt_1kg_jwl_far"
echo "FAR_BOTH_DONE"
