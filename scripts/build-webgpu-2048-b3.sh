#!/bin/bash
# Rebuild the Qwen3-Embedding-4B webgpu wasm at ctx 2048 / max_batch 3 — the
# grid-safe batch.
#
# WHY BATCH 3 (replaces the dying batch-4 build):
#   The first-prefill death at ctx2048 is a WebGPU DISPATCH-LIMIT bug, not a
#   memory bug (1 GiB bindings were proven fine). The mask kernel is a flat
#   b*s*s element loop with 256-thread workgroups, so its dispatch grid is
#   ceil(b*2048*2048/256) workgroups along gridDim.x. Dawn caps gridDim.x at
#   65,535: the validation error is swallowed by an error scope and the wasm
#   dies with a silent exit(1). Grids by batch:
#     b4 → 65,536  (dies — one over the cap)
#     b8 → 131,072 (dies)
#     b2 → 32,768  (fits — same as the working 1024/b8 build)
#     b3 → 49,152  (fits — chosen: best batch with headroom)
#   Workgroup size 256 is the webgpu target default ("max_num_threads": 256
#   in the compile args) and is confirmed by elimination (1024/b8 works at
#   32,768; b4 dies at 65,536). web-llm's EmbeddingPipeline auto-chunks input
#   batches by the wasm metadata max_batch_size, so app-side batches of any
#   size still work, just processed in groups of 3.
#
# Same env/sync pattern as build-webgpu-2048-b4.sh. Compile-only: the clean
# .bc rebuild is done by rebuild-clean.sh (COMPILE_SCRIPT=this script), which
# reverts the debug instrumentation, verifies the tvm-ffi b2c7712d pin, and
# rebuilds both web runtimes BEFORE this script runs.
#
# Usage: COMPILE_SCRIPT=build-webgpu-2048-b3.sh bash scripts/rebuild-clean.sh
set -euo pipefail
VENV=/home/ksara/mlc-venv
B4DIR=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC-b4
B3DIR=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC-b3
CONFIG=$B3DIR/mlc-chat-config.json
OUT=/home/ksara/dist/libs/qwen3-embedding-4b-q4f16_1-ctx2048_batch3-webgpu.wasm
WIN=/mnt/c/Projects/Qwen3-Embedding-WebLLM
MLC_LLM_SRC=/home/ksara/mlc-llm-src
EMSDK=/home/ksara/emsdk

# Sync the real def + fusion fix from the Windows source tree into the WSL
# source tree AND the wheel install (mlc-llm is a wheel here, not editable).
cp "$WIN/mlc-llm/python/mlc_llm/model/qwen3/qwen3_model.py" "$MLC_LLM_SRC/python/mlc_llm/model/qwen3/qwen3_model.py"
cp "$WIN/mlc-llm/python/mlc_llm/compiler_pass/fuse_add_norm.py" "$MLC_LLM_SRC/python/mlc_llm/compiler_pass/fuse_add_norm.py"
cp "$WIN/mlc-llm/python/mlc_llm/model/qwen3/qwen3_model.py" "$VENV/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"
cp "$WIN/mlc-llm/python/mlc_llm/compiler_pass/fuse_add_norm.py" "$VENV/lib/python3.12/site-packages/mlc_llm/compiler_pass/fuse_add_norm.py"
echo "synced real def + fusion fix"

# Batch-3 config: copy the batch-4 config dir, drop max_batch_size 4 -> 3.
rm -rf "$B3DIR"
cp -r "$B4DIR" "$B3DIR"
sed -i 's/"max_batch_size": 4/"max_batch_size": 3/' "$CONFIG"
grep -o '"max_batch_size": [0-9]*' "$CONFIG" | head -1

source "$EMSDK/emsdk_env.sh" >/dev/null
export MLC_LLM_SOURCE_DIR="$MLC_LLM_SRC"
export TVM_SOURCE_DIR="$MLC_LLM_SRC/3rdparty/tvm"
# tvm.support.emcc.find_wasm_lib anchors on TVM_HOME (NOT TVM_SOURCE_DIR).
export TVM_HOME="$TVM_SOURCE_DIR"

"$VENV/bin/python" -m mlc_llm compile "$CONFIG" \
  --device webgpu \
  -o "$OUT" 2>&1 | tee /home/ksara/compile-webgpu-2048-b3.log
echo "COMPILE_EXIT=${PIPESTATUS[0]}"

echo "==> verify metadata"
"$VENV/bin/python" "$WIN/scripts/verify-wasm-meta.py" "$OUT" --ctx 2048 --batch 3

echo "==> copy to Windows dist"
cp "$OUT" "$WIN/dist/libs/"
md5sum "$OUT"
echo "B3_BUILD_DONE"
