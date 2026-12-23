#!/usr/bin/env bash
# Build under this worktree only; consume its common checkout's existing redistributable SDK, read-only.
set -euo pipefail
cd "$(dirname "$0")/.."
common=$(realpath "$(git rev-parse --git-common-dir)")
asset_root=$(dirname "$common")
test -d "$asset_root/workspace/onnxruntime-linux-x64-1.20.1/include"
ulimit -v 4194304
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
cmake -S native -B build/r14-n -DGENESIS_RUNTIME=ON -DGENESIS_DEPTH_STUDY=ON "-DORT_ROOT=$asset_root/workspace/onnxruntime-linux-x64-1.20.1" -DCMAKE_BUILD_TYPE=Release
cmake --build build/r14-n --target genesis-sections -j2
c++ -std=c++17 -O2 -Wall -Wextra -pedantic native/runtime/r14_n_plan.cpp -ljsoncpp -o build/r14-n/r14-n-plan
sha256sum build/r14-n/r14-n-plan build/r14-n/runtime/genesis-sections "$asset_root/workspace/ed/section-model/manifest.json"
