#!/bin/bash
# Remaining Phase D blastFoam cases. Serial. Cheap studies first, then Far.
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
run "$ROOT/phase_d/resolution/ig/tnt_1kg_ig_dx4mm"
run "$ROOT/phase_d/resolution/ig/tnt_1kg_ig_dx2mm"
run "$ROOT/phase_d/resolution/ig/tnt_1kg_ig_dx1mm"
run "$ROOT/phase_d/resolution/jwl/tnt_1kg_jwl_dx2mm"
run "$ROOT/phase_d/resolution/jwl/tnt_1kg_jwl_dx1mm"
run "$ROOT/phase_d/mass/series_a/tnt_0.1kg_ig_A"
run "$ROOT/phase_d/mass/series_a/tnt_1kg_ig_A"
run "$ROOT/phase_d/mass/series_b/tnt_0.1kg_ig_B"
run "$ROOT/phase_d/resolution/ig/tnt_1kg_ig_dx0.25mm"
run "$ROOT/phase_d/mass/series_b/tnt_1kg_ig_B"
run "$ROOT/phase_d/mass/series_a/tnt_10kg_ig_A"
run "$ROOT/phase_d/matrix/far/tnt_1kg_ig_far"
run "$ROOT/phase_d/matrix/far/tnt_1kg_jwl_far"
run "$ROOT/phase_d/mass/series_b/tnt_10kg_ig_B"
echo "PHASE_D_QUEUE_DONE"
