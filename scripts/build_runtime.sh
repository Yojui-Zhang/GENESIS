#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ort="$PWD/workspace/onnxruntime-linux-x64-1.20.1"
if [[ ! -f "$ort/lib/libonnxruntime.so.1.20.1" ]]; then
  mkdir -p workspace
  curl -fsSL --retry 3 https://github.com/microsoft/onnxruntime/releases/download/v1.20.1/onnxruntime-linux-x64-1.20.1.tgz -o workspace/ort.tgz
  echo "67db4dc1561f1e3fd42e619575c82c601ef89849afc7ea85a003abbac1a1a105  workspace/ort.tgz" | sha256sum -c -
  tar xzf workspace/ort.tgz -C workspace
fi
cmake -S native -B build/native -DGENESIS_RUNTIME=ON -DORT_ROOT="$ort" -DCMAKE_INSTALL_PREFIX="$PWD/build/runtime" -DCMAKE_BUILD_TYPE=Release
cmake --build build/native -j4
cmake --install build/native
