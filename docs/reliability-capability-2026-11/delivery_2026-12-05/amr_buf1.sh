#!/bin/bash
source /opt/openfoam9/etc/bashrc
SRC=/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_20261205_190820
DST=/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_amr_buf3
rm -rf "$DST"
mkdir -p "$DST"
cp -a "$SRC/system" "$SRC/constant" "$SRC/0.orig" "$DST/"
rm -rf "$DST/constant/polyMesh"
rm -rf "$DST/0"
cp -a "$DST/0.orig" "$DST/0"
python3 - <<'PY'
from pathlib import Path
p = Path("/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_amr_buf3/system/setFieldsDict")
text = p.read_text()
text = text.replace("nBufferLayers 5;", "nBufferLayers 3;")
text = text.replace("nBufferLayers 1;", "nBufferLayers 3;")
p.write_text(text)
print("buffer", "nBufferLayers 1;" in text)
PY
python3 - <<'PY'
from pathlib import Path
p = Path("/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_amr_buf3/system/controlDict")
text = p.read_text()
text = text.replace("endTime         4e-05;", "endTime         2e-06;")
start = text.find("functions")
end = text.find("// ************************************************************************* //")
text = text[:start] + "functions\n{\n}\n\n" + text[end:]
p.write_text(text)
print("end and functions set")
PY
cd "$DST"
blockMesh > log.blockMesh 2>&1 || { echo BLOCK_FAIL; tail -30 log.blockMesh; exit 1; }
setRefinedFields > log.initialize 2>&1 || { echo REFINE_FAIL; tail -40 log.initialize; exit 1; }
echo REFINE_DONE
grep -E "Selected|Refined|nBuffer|mass" log.initialize | head -20
blastFoam > log.blastFoam 2>&1
echo BLAST_EXIT:$?
grep -E "Unrefined|Selected .*split|FOAM FATAL|^End$|Courant Number Mean" log.blastFoam | tail -30
tail -15 log.blastFoam
