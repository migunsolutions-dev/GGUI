#!/bin/bash
set -e
src=/home/naor/OpenFOAM/naor-9/run/Work/_ggui_stage2
cd "$src"
rm -rf hemi_interval_12_crash_repro hemi_domain_4d_crash_repro
cp -a hemi_interval_12 hemi_interval_12_crash_repro
cp -a hemi_domain_4d hemi_domain_4d_crash_repro
test -f hemi_interval_12_crash_repro/log.blastFoam.extend
test -f hemi_domain_4d_crash_repro/log.blastFoam.extend
echo preserved
