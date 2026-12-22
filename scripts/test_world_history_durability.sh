#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
unset PYTHONPATH
export PYTHONDONTWRITEBYTECODE=1 LC_ALL=C CUDA_VISIBLE_DEVICES="" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
exec "${WF2L1_PYTHON:-.venv/bin/python}" -B -m scripts.audit_world_history_durability "$@"
