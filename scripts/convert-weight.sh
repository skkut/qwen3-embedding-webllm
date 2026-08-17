#!/bin/bash
# Convert a Qwen3-Embedding HF model to MLC weights (shards + tensor-cache).
# Runs INSIDE WSL2 Ubuntu (mlc-llm linux wheels are the working toolchain).
#
# Prereqs in WSL (/home/ksara), see docs/TOOLCHAIN.md:
#   - mlc-venv: mlc-ai-nightly-cpu==0.26.dev246 + mlc-llm-nightly-cpu==0.26.dev5
#   - tvm-ffi built at the dev246 pin 21e30c3 (PyPI 0.1.13.post3 has an ABI
#     mismatch with the dev246 runtime)
#   - the HF download in /home/ksara/hf-model/<size>/ (scripts/download-hf.sh)
#
# Usage:
#   bash scripts/convert-weight.sh          # 4B / q4f16_1 (defaults)
#   MODEL_SIZE=8b QUANT=q4f16_1 bash scripts/convert-weight.sh
#
# Output lands in /home/ksara/dist/qwen3-embedding-<size>-<quant>-MLC/ and is
# copied back to C:\Projects\Qwen3-Embedding-WebLLM\dist\ by copy-dist.ps1.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common-env.sh
source "$SCRIPT_DIR/common-env.sh"

VENV=/home/ksara/mlc-venv
mkdir -p "$(dirname "$CONFIG_DIR")"

"$VENV/bin/python" -m mlc_llm convert_weight "$HF_DIR/" \
  --model-type qwen3-embedding \
  --quantization "$QUANT" \
  --device cpu \
  -o "$CONFIG_DIR" 2>&1 | tee "/home/ksara/convert-${MODEL_ID}-${QUANT}.log"

echo "CONVERT_EXIT=${PIPESTATUS[0]}"
