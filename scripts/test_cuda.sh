#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 USE_TF=0
.venv/bin/python -c 'import torch; print(torch.__version__, torch.cuda.get_device_name(0))'
.venv/bin/python -m pytest -q -rs "$@"
