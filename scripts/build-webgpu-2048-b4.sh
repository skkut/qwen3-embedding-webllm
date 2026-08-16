#!/bin/bash
# Rebuild the Qwen3-Embedding-4B webgpu wasm at ctx 2048 / max_batch 4.
#
# Why batch 4: the ctx2048/batch8 build's attention plan needs a
# [8, 32, 2048, 2048] f16 qk^t buffer = EXACTLY 2 GiB. WebGPU caps
# maxStorageBufferBindingSize at 2 GiB - 4, so any binding of that buffer
# fails validation and the first prefill dies with a silent wasm exit(1)
# (tvmjs throws before createBuffer — no GPU error event, no allocation
# log). At batch 4 the same shape is 1 GiB — safely bindable.
# The pipeline auto-chunks input batches by max_batch_size (web-llm
# EmbeddingPipeline.embedStep: `begin += this.maxBatchSize`), so larger
# app-side batches still work, just processed in groups of 4.
#
# Same env/sync pattern as build-webgpu-real.sh (mlc-llm is a wheel, not
# editable; TVM_HOME anchors find_wasm_lib).
#
# Usage: wsl -e bash /mnt/c/Projects/Qwen3-Embedding-WebLLM/scripts/build-webgpu-2048-b4.sh
set -euo pipefail
VENV=/home/ksara/mlc-venv
CONFIG=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC-b4/mlc-chat-config.json
OUT=/home/ksara/dist/libs/qwen3-embedding-4b-q4f16_1-ctx2048_batch4-webgpu.wasm
MLC_LLM_SRC=/home/ksara/mlc-llm-src
EMSDK=/home/ksara/emsdk
WIN=/mnt/c/Projects/Qwen3-Embedding-WebLLM

# Sync the real def + fusion fix from the Windows source tree into the WSL
# source tree AND the wheel install (mlc-llm is a wheel here, not editable).
cp "$WIN/mlc-llm/python/mlc_llm/model/qwen3/qwen3_model.py" "$MLC_LLM_SRC/python/mlc_llm/model/qwen3/qwen3_model.py"
cp "$WIN/mlc-llm/python/mlc_llm/compiler_pass/fuse_add_norm.py" "$MLC_LLM_SRC/python/mlc_llm/compiler_pass/fuse_add_norm.py"
cp "$WIN/mlc-llm/python/mlc_llm/model/qwen3/qwen3_model.py" "$VENV/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"
cp "$WIN/mlc-llm/python/mlc_llm/compiler_pass/fuse_add_norm.py" "$VENV/lib/python3.12/site-packages/mlc_llm/compiler_pass/fuse_add_norm.py"
echo "synced real def + fusion fix"

source "$EMSDK/emsdk_env.sh" >/dev/null
export MLC_LLM_SOURCE_DIR="$MLC_LLM_SRC"
export TVM_SOURCE_DIR="$MLC_LLM_SRC/3rdparty/tvm"
# tvm.support.emcc.find_wasm_lib anchors on TVM_HOME (NOT TVM_SOURCE_DIR).
export TVM_HOME="$TVM_SOURCE_DIR"

ls -la "$MLC_LLM_SRC/web/dist/wasm/" | head -5

"$VENV/bin/python" -m mlc_llm compile "$CONFIG" \
  --device webgpu \
  -o "$OUT" 2>&1 | tee /home/ksara/compile-webgpu-2048-b4.log

echo "COMPILE_EXIT=${PIPESTATUS[0]}"
