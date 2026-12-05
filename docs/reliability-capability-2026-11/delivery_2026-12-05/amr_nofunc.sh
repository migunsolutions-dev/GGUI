#!/bin/bash
source /opt/openfoam9/etc/bashrc
DST=/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_amr_buf1
python3 - <<'PY'
from pathlib import Path
p = Path("/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_amr_buf1/system/controlDict")
text = p.read_text()
start = text.find("functions")
end = text.find("// ************************************************************************* //")
text = text[:start] + "functions\n{\n}\n\n" + text[end:]
p.write_text(text)
print("functions cleared", "probes3d" not in text)
PY
cd "$DST"
rm -rf postProcessing
blastFoam > log.blastFoam 2>&1
echo BLAST_EXIT:$?
grep -E "Unrefined|Refined from|FOAM FATAL|End$|Courant Number Mean" log.blastFoam | tail -40
tail -8 log.blastFoam
