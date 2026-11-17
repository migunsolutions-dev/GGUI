#!/bin/bash
# Extract the installed blastFoam E0 / e0 read path. Read-only.
set -eo pipefail
BF="${HOME}/OpenFOAM/naor-9/run/blastfoam"
echo "BLASTFOAM=$BF"
echo "=== activationModel files ==="
find "$BF" -name '*activationModel*' -type f | head -n 40
echo "=== E0 / e0 / dimPressure hits ==="
rg -n "E0|e0_|dimPressure|dimEnergy" "$BF/src" --glob '*activation*' | head -n 80
echo "=== activationModel.C excerpt ==="
FILE=$(find "$BF" -name 'activationModel.C' | head -n 1)
echo "FILE=$FILE"
if [ -n "$FILE" ]; then
  nl -ba "$FILE" | sed -n '1,220p'
fi
