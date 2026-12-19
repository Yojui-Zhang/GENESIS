#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ort="$PWD/workspace/onnxruntime-linux-x64-1.20.1"
if [[ ! -f "$ort/lib/libonnxruntime.so.1.20.1" ]]; then
    echo 'First provision the CPU SDK with bash scripts/build_runtime.sh' >&2
    exit 1
fi
cmake -S native -B build/ed -DGENESIS_RUNTIME=ON -DORT_ROOT="$ort" -DCMAKE_BUILD_TYPE=Release
cmake --build build/ed --target genesis-sections genesis-crossings -j3
