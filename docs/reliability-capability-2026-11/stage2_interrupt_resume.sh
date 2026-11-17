#!/bin/bash
# Interrupt a running AMR case the way the GUI does (stopAt writeNow), then
# resume it. OpenFOAM's timeStamp monitor ignores a controlDict change whose
# mtime is less than fileModificationSkew (10 s) newer than the watched copy,
# so the publish waits until that window has passed.
source /opt/openfoam9/etc/bashrc
set -e
case="/home/naor/OpenFOAM/naor-9/run/Work/_ggui_stage2/hemi_interval_12_interrupt"
cd "$case"

python3 - <<'PY'
import re
path = "system/controlDict"
text = open(path).read()
text = re.sub(r"startFrom\s+[^;]+;", "startFrom latestTime;", text, count=1)
text = re.sub(r"stopAt\s+[^;]+;", "stopAt endTime;", text, count=1)
text = re.sub(r"endTime\s+[^;]+;", "endTime 4e-05;", text, count=1)
open(path, "w").write(text)
print("armed latestTime -> 4e-05")
PY

blastFoam > log.interrupt2 2>&1 &
pid=$!
echo "pid $pid"
sleep 12
if ! kill -0 "$pid" 2>/dev/null; then
    echo "solver exited before the interrupt"
    wait "$pid" || true
    exit 1
fi
if ! grep -q "Refined from" log.interrupt2; then
    echo "no refinement before the interrupt"
    kill "$pid" || true
    exit 1
fi

python3 - <<'PY'
import re
path = "system/controlDict"
text = open(path).read()
text = re.sub(r"stopAt\s+[^;]+;", "stopAt writeNow;", text, count=1)
open(path, "w").write(text)
print("published writeNow")
PY

set +e
wait "$pid"
echo "INTERRUPT_EXIT:$?"
set -e
grep -n "Re-reading object" log.interrupt2 | head -5
python3 - <<'PY'
import os
names=[]
for name in os.listdir("."):
    try:
        value=float(name)
    except ValueError:
        continue
    if os.path.isdir(os.path.join(name, "polyMesh")):
        names.append((value, name))
names.sort()
print("latest", names[-1][1])
print("times", " ".join(name for _, name in names))
PY
