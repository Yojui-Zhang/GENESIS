#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
study=study_pair
if [[ ${1:-} == --local ]]; then
    study=study_local_effect
elif [[ ${1:-} == --mechanisms ]]; then
    study=study_mechanisms
elif [[ ${1:-} == --wl2 ]]; then
    study=study_wl2
elif [[ ${1:-} == --onset ]]; then
    study=study_onset
elif [[ ${1:-} == --velocity ]]; then
    study=study_velocity
elif [[ ${1:-} == --fusion ]]; then
    study=study_fusion
elif [[ ${1:-} == --binding ]]; then
    study=study_binding
elif [[ ${1:-} == --corroborate ]]; then
    study=study_corroborate
elif [[ ${1:-} == --anchor ]]; then
    study=study_anchor
elif (( $# )); then
    exit 2
fi
mkdir -p workspace/phase2
out=$(mktemp -d workspace/phase2/pair-XXXXXXXX)
echo "$out"
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_tracks.cpp $(pkg-config --cflags --libs Qt5Core sqlite3 jsoncpp) -o "$out/tracks"
timeout 240 .venv/bin/python -m scripts.$study "$out"
