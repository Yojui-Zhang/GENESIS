#!/usr/bin/env bash
# Keep host ROS and system pytest plugins out of the project interpreter.
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 USE_TF=0
if [[ ${1:-} == --require-cuda ]]; then
  shift
  .venv/bin/python -c 'import torch; print(torch.__version__, torch.cuda.get_device_name(0))'
fi
exec .venv/bin/python -m pytest -q -rs "$@"
