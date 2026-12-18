#!/usr/bin/env bash
# One locked experiment per invocation. Preserve individual outputs and rejected cases.
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HF_HUB_OFFLINE=1
stage=${1:?choose A, BC, edt or shapes}
out=${2:-workspace/p2/test_$stage}
workers=${3:-3}
common=(--split test --audit --workers "$workers")
case "$stage" in
 A) methods=(linear legacy-70 control{17,31,47}-70 control17 cell17 cell17-70 compact no_extrema
             wide{17,31,47} wide17-70 feedback17-i{1,2,4,8} feedback17-i2-f{1,2,4,8} feedback{31,47}-i2-f4)
    common+=(--keep control17-70 wide17 feedback17-i2-f4) ;;
 BC) methods=(depth-legacy-{hull,keep,learned,wall,keep-snap} depth-wide{17,31,47}-wall-snap
              depth-wide17-keep-snap depth-wide17-wall-snap-{noise,missing} depth-legacy-keep-{noise,missing} rays24 rays70)
     common+=(--keep depth-legacy-keep depth-wide17-wall-snap rays70) ;;
 edt|shapes) methods=(linear legacy-70 wide17 wide31 wide47 wide17-r17 wide31-r31 wide47-r47)
    if [[ "$stage" == shapes ]]; then
        common+=(--condition synthetic --root workspace/p2/shapes)
    else
        common+=(--condition quantized)
    fi ;;
 *) echo "expected A, BC, edt or shapes" >&2; exit 2 ;;
esac
.venv/bin/python -u scripts/evaluate_layers.py "$out" "${methods[@]}" "${common[@]}"
