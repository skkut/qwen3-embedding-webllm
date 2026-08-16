#!/bin/bash
# Regenerate mlc-chat-config.json at context window 2048 (chunk == ctx,
# the web-llm EmbeddingPipeline contract). Runs INSIDE WSL2.
#
# Why: the app builds up to 1600 chars of per-image text; Qwen3's tokenizer
# tokenizes CJK-heavy metadata ~0.81 tokens/char, so 1600 chars → 1296 tokens
# > the old 1024 window → EmbeddingExceedContextWindowSizeError per image.
# Rebuilding at 2048 gives headroom (1296 < 2048) while keeping the app's
# weighting design (prompt x10, tags x8, models x5) intact.
#
# Usage: wsl -e bash /mnt/c/Projects/Qwen3-Embedding-WebLLM/scripts/gen-config-2048.sh
set -euo pipefail
VENV=/home/ksara/mlc-venv
HF=/home/ksara/hf-model
CONFIG_DIR=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC

"$VENV/bin/python" -m mlc_llm gen_config "$HF" \
  --model-type qwen3-embedding \
  --quantization q4f16_1 \
  --conv-template LM \
  --context-window-size 2048 \
  --prefill-chunk-size 2048 \
  --max-batch-size 8 \
  -o "$CONFIG_DIR"

# Gate: the compiled wasm's layout is baked from THIS config — verify before compiling.
"$VENV/bin/python" - "$CONFIG_DIR/mlc-chat-config.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1]))
ctx, chunk = c["context_window_size"], c["prefill_chunk_size"]
mb = c.get("model_config", {}).get("max_batch_size")
assert ctx == 2048 and chunk == 2048, f"ctx={ctx} chunk={chunk} — expected 2048/2048"
assert mb == 8, f"max_batch_size={mb} — expected 8"
print(f"GEN_CONFIG_OK ctx={ctx} chunk={chunk} batch={mb}")
PY
