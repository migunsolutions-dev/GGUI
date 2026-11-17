#!/bin/bash
set -eo pipefail
ROOT="/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch"
sed -i 's/\r$//' "$ROOT/run_phase_d_1d.sh"
for CASE in \
  "$ROOT/phase_d/resolution/ig/tnt_1kg_ig_dx4mm" \
  "$ROOT/phase_d/resolution/ig/tnt_1kg_ig_dx2mm" \
  "$ROOT/phase_d/resolution/ig/tnt_1kg_ig_dx1mm" \
  "$ROOT/phase_d/resolution/jwl/tnt_1kg_jwl_dx2mm" \
  "$ROOT/phase_d/resolution/jwl/tnt_1kg_jwl_dx1mm"
do
  if [ -f "$CASE/log.blastFoam" ] && grep -q '^End$' "$CASE/log.blastFoam"; then
    echo "SKIP_DONE $CASE"
    continue
  fi
  bash "$ROOT/run_phase_d_1d.sh" "$CASE"
done
echo "RES_COARSE_DONE"
