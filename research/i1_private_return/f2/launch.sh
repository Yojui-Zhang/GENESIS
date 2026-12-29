#!/usr/bin/env bash
# Sole actual launch after exact frozen source/guard review and source staging.
set -euo pipefail
[[ $# == 3 ]]
cd -- "$(dirname -- "$0")"
runtime=/opt/codex/runtimes/codex-primary-runtime/dependencies/python
exec /usr/bin/timeout --signal=TERM --kill-after=1s 24s \
  /usr/bin/taskset -c 0 /usr/bin/prlimit --fsize=524288:524288 --core=0:0 \
  -- "$runtime/bin/python3.12" -I -B supervisor.py run "$1" "$2" "$3"
