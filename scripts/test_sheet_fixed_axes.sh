#!/usr/bin/env bash
# Opt-in entry only. No dependency downloads, existing results or shared builds.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=""
unset PYTHONPATH
exec .venv/bin/python -B -m scripts.audit_sheet_fixed_axes "$@"
