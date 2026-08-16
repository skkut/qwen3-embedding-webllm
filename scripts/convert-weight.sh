#!/bin/bash
# Qwen3-Embedding-4B -> MLC q4f16_1 weight conversion.
# Runs INSIDE WSL2 Ubuntu (mlc-llm linux wheels are the working toolchain).
#
# Prereqs in WSL (/home/ksara):
#   - mlc-venv: mlc-ai-nightly-cpu==0.26.dev246 + mlc-llm-nightly-cpu==0.26.dev5
#   - tvm-ffi built at the dev246 pin 21e30c3 (PyPI 0.1.13.post3 has an ABI
#     mismatch with the dev246 runtime; see docs/TOOLCHAIN.md)
#   - hf-model/ : HuggingFace Qwen/Qwen3-Embedding-4B download
#
# Output lands in /home/ksara/dist/... and is copied back to
# C:\Projects\Qwen3-Embedding-WebLLM\dist\ by copy-dist.ps1.

set -euo pipefail
VENV=/home/ksara/mlc-venv
MODEL_DIR=/home/ksara/hf-model
OUT=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC

mkdir -p "$(dirname "$OUT")"

"$VENV/bin/python" -m mlc_llm convert_weight "$MODEL_DIR/" \
  --model-type qwen3-embedding \
  --quantization q4f16_1 \
  --device cpu \
  -o "$OUT" 2>&1 | tee /home/ksara/convert.log

echo "CONVERT_EXIT=${PIPESTATUS[0]}"
