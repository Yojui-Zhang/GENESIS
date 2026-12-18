#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export USE_TF=0 HF_HUB_OFFLINE=1
data=${1:?supply input train/val JSONL}
out=${2:?supply a new output JSONL}
if [[ "${QWEN_BACKEND:-llama}" == strata ]]; then
    .venv/bin/python -m genesis_lite distill-scenes --teacher "${STRATA_MODEL:?set the Strata model ID}" \
        --strata-port "${STRATA_PORT:-8095}" --data "$data" --out "$out"
    test -s "$out"
    exit
fi
[[ "${QWEN_BACKEND:-llama}" == llama ]] || { echo 'Unknown QWEN_BACKEND' >&2; exit 2; }
model="$PWD/models/qwen4-35b-a3b-uncensored/qwen4-35b-a3b-uncensored-NU-IQ2_XS.gguf"
server=${LLAMA_SERVER:-workspace/llama/build/bin/llama-server}
port=${LLAMA_PORT:-18941}
[[ -f "$model" && -x "$server" && -s "$data" && ! -e "$out" ]] || {
    echo 'Check teacher, llama-server, data and output paths' >&2
    exit 1
}
mkdir -p "$(dirname "$out")"
"$server" -m "$model" --host 127.0.0.1 --port "$port" -np 1 -c 8192 -t "${THREADS:-6}" \
    -ngl "${GPU_LAYERS:-0}" --no-warmup > "$out.server.log" 2>&1 &
pid=$!
cleanup() { kill "$pid" 2>/dev/null || true; wait "$pid" || true; }
trap cleanup EXIT
for attempt in {1..300}; do
    if ! kill -0 "$pid" 2>/dev/null; then tail -20 "$out.server.log"; exit 1; fi
    if curl --noproxy '*' --max-time 2 -fs "http://127.0.0.1:$port/health" > /dev/null; then
        .venv/bin/python -m genesis_lite distill-scenes --teacher "$model" --gguf-port "$port" \
            --data "$data" --out "$out"
        test -s "$out"
        exit
    fi
    sleep 1
done
echo 'llama-server startup timed out' >&2
exit 1
