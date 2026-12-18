#!/usr/bin/env bash
# The offline teacher links to libtorch. No libtorch dependency is added to genesis-run.
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
readarray -t torch_info < <(.venv/bin/python -c 'import torch, pathlib; print(pathlib.Path(torch.__file__).parent); print(int(torch.compiled_with_cxx11_abi()))')
cmake -S native/teachers -B build/teachers -DCMAKE_BUILD_TYPE=Release \
    -DTORCH_ROOT="${torch_info[0]}" -DTORCH_ABI="${torch_info[1]}" -DCMAKE_INSTALL_PREFIX="$PWD/build/runtime"
cmake --build build/teachers -j "${JOBS:-3}"
cmake --install build/teachers
