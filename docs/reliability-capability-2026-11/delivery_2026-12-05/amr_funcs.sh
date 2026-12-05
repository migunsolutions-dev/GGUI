#!/bin/bash
source /opt/openfoam9/etc/bashrc
DST=/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_amr_buf3
python3 - <<'PY'
from pathlib import Path
p = Path("/home/naor/OpenFOAM/naor-9/run/Work/Case_3D_amr_buf3/system/controlDict")
text = p.read_text().replace("endTime         4e-05;", "endTime         2e-06;")
start = text.find("functions")
end = text.find("// ************************************************************************* //")
functions = """functions
{
    impulse
    {
        type            impulse;
        libs            ( "libfieldFunctionObjects.so" );
        executeControl  timeStep;
        executeInterval 1;
        writeControl    writeTime;
        pRef            101325;
    }
    overpressure
    {
        type            overpressure;
        libs            ( "libfieldFunctionObjects.so" );
        executeControl  timeStep;
        executeInterval 1;
        writeControl    writeTime;
        store           yes;
        pRef            101325;
    }
}

"""
text = text[:start] + functions + text[end:]
p.write_text(text)
print("functions restored without probes")
PY
cd "$DST"
rm -rf postProcessing
find . -mindepth 1 -maxdepth 1 -type d ! -name 0 ! -name 0.orig ! -name constant ! -name system -exec rm -rf {} +
blastFoam > log.funcs.blastFoam 2>&1
echo BLAST_EXIT:$?
grep -E "Unrefined from|FOAM FATAL|Segmentation|End$" log.funcs.blastFoam | tail -15
tail -8 log.funcs.blastFoam
