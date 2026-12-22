#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
study=study_scale
options=()
if [[ $# == 1 && $1 == --budgets ]]; then
    study=study_budgets
elif [[ $# == 1 && $1 == --timing ]]; then
    study=study_timing
elif [[ $# == 1 && $1 == --bounds ]]; then
    study=study_bounds
elif [[ $# == 1 && $1 == --projection ]]; then
    study=study_projection
elif [[ $# == 1 && $1 == --witness ]]; then
    study=study_witness
elif [[ $# == 1 && $1 == --futures ]]; then
    study=study_futures
elif [[ $# == 1 && $1 == --delays ]]; then
    study=study_delays
elif [[ $# == 1 && $1 == --ambiguity ]]; then
    study=study_ambiguity
elif [[ $# == 1 && $1 == --decisions ]]; then
    study=study_decisions
elif [[ $# == 1 && $1 == --sensor ]]; then
    study=study_sensor
elif [[ $# == 1 && $1 == --reliability ]]; then
    study=study_reliability
elif [[ $# == 1 && $1 == --beliefs ]]; then
    study=study_beliefs
elif [[ $# == 1 && $1 == --beliefs-replication ]]; then
    study=study_beliefs
    options=(--replicate)
elif [[ $# == 1 && $1 == --counterevidence ]]; then
    study=study_counterevidence
elif [[ $# == 1 && $1 == --trust ]]; then
    study=study_trust
elif [[ $# == 1 && $1 == --active-view ]]; then
    study=study_active_view
elif [[ $# == 1 && $1 == --receipts ]]; then
    study=study_receipts
elif [[ $# == 1 && $1 == --receipt-stream ]]; then
    study=study_receipt_stream
elif [[ $# == 1 && $1 == --receipt-window ]]; then
    study=study_receipt_window
elif [[ $# == 1 && $1 == --receipt-allocation ]]; then
    study=study_receipt_allocation
elif [[ $# == 1 && $1 == --receipt-bias ]]; then
    study=study_receipt_bias
elif [[ $# == 1 && $1 == --receipt-cross-calibration ]]; then
    study=study_receipt_cross_calibration
elif [[ $# == 1 && $1 == --receipt-position-anchor ]]; then
    study=study_receipt_position_anchor
elif (( $# )); then
    exit 2
fi
root=${GENESIS_ROOT:+$GENESIS_ROOT/runs}
root=${root:-workspace/phase4}
mkdir -p "$root"
out=$(mktemp -d "$root/dense-XXXXXXXX")
echo "$out"
g++ -std=c++17 -O2 -Wall -Wextra -Wno-deprecated-copy -fPIC -Inative/world -Inative/runtime tests/world_tracks.cpp -o "$out/tracks"
if [[ $study == study_receipt_position_anchor ]]; then
    :  # R4z uses tracks only: no clean History reader or Qt/SQLite.
elif [[ $study == study_active_view || $study == study_receipts || $study == study_receipt_* ]]; then
    g++ -std=c++17 -O2 -Wall -Wextra -fPIC -Inative/world tests/active_history.cpp -o "$out/history" $(pkg-config --cflags --libs Qt5Core sqlite3)
fi
"${GENESIS_PYTHON:-.venv/bin/python}" -B -m "scripts.$study" "$out" "${options[@]}"
