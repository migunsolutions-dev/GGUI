#!/bin/bash
# Mass B 10 kg only. Do not rerun aborted Series A 10 kg.
set -eo pipefail
ROOT="/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch"
sed -i 's/\r$//' "$ROOT/run_phase_d_1d.sh"
CASE="$ROOT/phase_d/mass/series_b/tnt_10kg_ig_B"
if [ -f "$CASE/log.blastFoam" ] && grep -q '^End$' "$CASE/log.blastFoam"; then
  echo "SKIP_DONE $CASE"
  exit 0
fi
bash "$ROOT/run_phase_d_1d.sh" "$CASE"
echo "MASS_B_10_DONE"
