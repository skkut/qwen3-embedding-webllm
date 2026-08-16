#!/bin/bash
# Generate mlc-chat-config.json for Qwen3-Embedding-4B (q4f16_1, ctx 1024, batch 8).
# Runs INSIDE WSL2 Ubuntu (same venv as convert-weight.sh).
#
# Constraint (web-llm EmbeddingPipeline, read from 0.2.84 lib/index.js):
#   - prefill_chunk_size MUST equal context_window_size (JS throws otherwise)
#   - sliding_window_size stays -1
#   - max_batch_size lands in the wasm _metadata and must be > 0
#   - conv-template LM: minimal template; the model never generates text.

set -euo pipefail
VENV=/home/ksara/mlc-venv
MODEL_DIR=/home/ksara/hf-model
OUT=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC

"$VENV/bin/python" -m mlc_llm gen_config "$MODEL_DIR/" \
  --model-type qwen3-embedding \
  --quantization q4f16_1 \
  --conv-template LM \
  --context-window-size 1024 \
  --prefill-chunk-size 1024 \
  --max-batch-size 8 \
  -o "$OUT/" 2>&1 | tee /home/ksara/gen-config.log

echo "GEN_CONFIG_EXIT=${PIPESTATUS[0]}"
