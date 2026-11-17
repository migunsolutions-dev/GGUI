#!/bin/bash
set -eo pipefail
ROOT="/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch"
sed -i 's/\r$//' "$ROOT/run_phase_d_1d.sh"
bash "$ROOT/run_phase_d_1d.sh" "$ROOT/phase_d/matrix/mid/tnt_1kg_ig_mid"
bash "$ROOT/run_phase_d_1d.sh" "$ROOT/phase_d/matrix/mid/tnt_1kg_jwl_mid"
echo "MID_BOTH_DONE"
