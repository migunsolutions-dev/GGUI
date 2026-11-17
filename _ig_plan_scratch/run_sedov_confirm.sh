#!/bin/bash
set -eo pipefail
ROOT="/mnt/c/Users/migun/Desktop/GGUI/_ig_plan_scratch"
SRC="/home/naor/OpenFOAM/naor-9/run/blastfoam/validation/blastFoam/Sedov/Sedov_2D"
CASE="$ROOT/Sedov_2D"
mkdir -p "$ROOT"
rm -rf "$CASE"
cp -a "$SRC" "$CASE"
cd "$CASE"
for f in 0/*.orig; do
  [ -f "$f" ] || continue
  cp "$f" "${f%.orig}"
done
echo "=== phaseProperties ==="
sed -n '15,55p' constant/phaseProperties
echo "=== fvSchemes flux ==="
grep -E "fluxScheme|application|maxCo|endTime" system/fvSchemes system/controlDict
set +e
source /opt/openfoam9/etc/bashrc
source /home/naor/OpenFOAM/naor-9/run/blastfoam/etc/bashrc
set -e
export PATH="$HOME/OpenFOAM/naor-9/platforms/linux64GccDPInt32Opt/bin:$PATH"
echo "=== blastFoam ==="
command -v blastFoam
blastFoam -help >/dev/null 2>&1 || true
blockMesh > log.blockMesh 2>&1
setFields > log.setFields 2>&1
blastFoam > log.blastFoam 2>&1
echo "EXIT:$?"
echo "=== first 90 log lines ==="
head -n 90 log.blastFoam
echo "=== last 25 ==="
tail -n 25 log.blastFoam
