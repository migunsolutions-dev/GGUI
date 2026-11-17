#!/bin/bash
sed -n '110,150p' /home/naor/OpenFOAM/naor-9/run/blastfoam/src/compressibleSystem/compressibleBlastSystem/compressibleBlastSystem.C
echo '----- twoPhase -----'
sed -n '220,255p' /home/naor/OpenFOAM/naor-9/run/blastfoam/src/compressibleSystem/twoPhaseCompressibleSystem/twoPhaseCompressibleSystem.C
