#!/bin/bash
# Generate mlc-chat-config.json for a Qwen3-Embedding build.
# Runs INSIDE WSL2 Ubuntu (same venv as convert-weight.sh).
#
# Usage:
#   bash scripts/gen-config.sh              # 4B / q4f16_1 / ctx2048 / batch2
#   MODEL_SIZE=8b QUANT=q4f16_1 bash scripts/gen-config.sh
#
# Constraints (web-llm EmbeddingPipeline, read from 0.2.84 lib/index.js):
#   - prefill_chunk_size MUST equal context_window_size (JS throws otherwise)
#   - sliding_window_size stays -1
#   - max_batch_size lands in the wasm _metadata and must be > 0
#   - conv-template LM: minimal template; the model never generates text.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common-env.sh
source "$SCRIPT_DIR/common-env.sh"

VENV=/home/ksara/mlc-venv
mkdir -p "$CONFIG_DIR"

"$VENV/bin/python" -m mlc_llm gen_config "$HF_DIR/" \
  --model-type qwen3-embedding \
  --quantization "$QUANT" \
  --conv-template LM \
  --context-window-size "$CTX_WINDOW" \
  --prefill-chunk-size "$CTX_WINDOW" \
  --max-batch-size "$MAX_BATCH" \
  -o "$CONFIG_DIR/" 2>&1 | tee "/home/ksara/gen-config-${MODEL_ID}-${QUANT}.log"

echo "GEN_CONFIG_EXIT=${PIPESTATUS[0]}"
