#!/bin/bash
# Rebuild the Qwen3-Embedding-4B webgpu wasm from the REAL model def:
#   - qwen3_model.py: full 36-layer attention prefill, mask-aware per-row
#     last-token pooling (index_last_token), L2 norm, pooled at j==0
#     (the "BISECT ROUND 2" stub that produced the degenerate wasm is gone)
#   - fuse_add_norm.py: batched-prefill add+rms_norm variant so a batched
#     [b, s, h] grid doesn't get the decode kernel's broken layout guards
# Runs INSIDE WSL2. Output goes to dist/libs/...-v2.wasm (not the deployed
# name); copy/deploy is a deliberate separate step.
#
# Usage: wsl -e bash /mnt/c/Projects/Qwen3-Embedding-WebLLM/scripts/build-webgpu-real.sh
set -euo pipefail
VENV=/home/ksara/mlc-venv
CONFIG=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC/mlc-chat-config.json
OUT=/home/ksara/dist/libs/qwen3-embedding-4b-q4f16_1-ctx1024_batch8-webgpu-v2.wasm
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

"$VENV/bin/python" -m mlc_llm compile "$CONFIG" \
  --device webgpu \
  -o "$OUT" 2>&1 | tee /home/ksara/compile-webgpu-v2.log

echo "COMPILE_EXIT=${PIPESTATUS[0]}"
