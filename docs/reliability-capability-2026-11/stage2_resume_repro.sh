#!/bin/bash
source /opt/openfoam9/etc/bashrc
set -e
name="$1"
end_time="$2"
case="/home/naor/OpenFOAM/naor-9/run/Work/_ggui_stage2/$name"
cd "$case"
python3 - "$end_time" <<'PY'
import re, sys
end_time = sys.argv[1]
path = "system/controlDict"
text = open(path).read()
text = re.sub(r"startFrom\s+[^;]+;", "startFrom latestTime;", text, count=1)
text = re.sub(r"endTime\s+[^;]+;", "endTime %s;" % end_time, text, count=1)
open(path, "w").write(text)
print("patched", end_time)
PY
echo "running $name"
blastFoam > log.restart_fix 2>&1
echo "EXIT:$?"
