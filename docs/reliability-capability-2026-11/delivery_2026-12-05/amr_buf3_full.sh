#!/bin/bash
source /opt/openfoam9/etc/bashrc
DST=/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_amr_buf3
python3 - <<'PY'
from pathlib import Path
p = Path("/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_amr_buf3/system/controlDict")
text = p.read_text().replace("endTime         2e-06;", "endTime         4e-05;")
p.write_text(text)
print("endTime" , "4e-05" in text)
PY
cd "$DST"
rm -rf postProcessing
find . -mindepth 1 -maxdepth 1 -type d ! -name 0 ! -name 0.orig ! -name constant ! -name system ! -name processor* -exec rm -rf {} +
blastFoam > log.blastFoam 2>&1
echo BLAST_EXIT:$?
grep -E "Unrefined from|FOAM FATAL|^End$" log.blastFoam | tail -20
tail -12 log.blastFoam
