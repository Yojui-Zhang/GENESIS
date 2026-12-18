#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
unset PYTHONPATH
export USE_TF=0 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
mkdir -p workspace
run=$(mktemp -d workspace/semantic-XXXXXXXX)
echo "$run"
exec > >(tee "$run/train.log") 2>&1
python_bin=.venv/bin/python
config=${CONFIG:-configs/train_cuda.json}
student=models/qwen3-0.6b
teacher=models/qwen3-8b
for split in train val test; do
  "$python_bin" -m genesis_lite.cinema_cli semantic-data --split "$split" --count "${COUNT:-12}" --out "$run/$split.jsonl"
done
case "${MODE:-distill}" in
  supervised)
    cat "$run/train.jsonl" "$run/val.jsonl" > "$run/sft.jsonl"
    ;;
  qwen4)
    bash scripts/distill_qwen4.sh "$run/train.jsonl" "$run/accepted.jsonl"
    cat "$run/accepted.jsonl" "$run/val.jsonl" > "$run/sft.jsonl"
    ;;
  distill)
    "$python_bin" -m genesis_lite --config "$config" distill-scenes --teacher "$teacher" --quant4 --data "$run/train.jsonl" --out "$run/accepted.jsonl"
    if [[ ! -s "$run/accepted.jsonl" ]]; then
      echo "No verified teacher answers. See $run/accepted.rejected.jsonl" >&2
      exit 1
    fi
    cat "$run/accepted.jsonl" "$run/val.jsonl" > "$run/sft.jsonl"
    ;;
  *) echo "MODE must be supervised, distill or qwen4" >&2; exit 2 ;;
esac
"$python_bin" -m genesis_lite --config "$config" train-semantic --base "$student" --data "$run/sft.jsonl" --out "$run/adapter" --epochs "${EPOCHS:-1}" --accum "${ACCUM:-4}"
if [[ "${EVAL:-0}" == 1 ]]; then
  "$python_bin" -m genesis_lite --config "$config" evaluate --student "$student" --adapter "$run/adapter" --data "$run/test.jsonl" --out "$run/test.json" --nll
fi
