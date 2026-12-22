#!/usr/bin/env bash
# Opt-in local or source-only, independently generated synthetic replica.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=""
unset PYTHONPATH
py="${GENESIS_B41C_PYTHON:-.venv/bin/python}"
exec "$py" -B -m scripts.audit_sheet_static_distance "$@"
