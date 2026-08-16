#!/bin/bash
# Rebuild the Qwen3-Embedding-4B webgpu wasm at ctx 2048 / max_batch 2 — the
# FINAL answer (replaces batch-3, which replaced the dying batch-4).
#
# WHY BATCH 2 (the full story):
#   1. DISPATCH-LIMIT bug (batch-4/8): the mask kernel is a flat b*s*s element
#      loop with 256-thread workgroups, so its dispatch grid is
#      ceil(b*2048*2048/256) along gridDim.x. Dawn caps gridDim.x at 65,535;
#      the validation error is swallowed by an error scope and the wasm dies
#      with a silent exit(1). b4 → 65,536 (dies), b8 → 131,072 (dies),
#      b2 → 32,768 (fits), b3 → 49,152 (fits).
#   2. BUFFER-SIZE bug (batch-3, discovered after b3 compiled): tvmjs 0.2.84
#      requests requiredLimits.maxBufferSize = maxStorageBufferBindingSize =
#      1 GiB (lib/index.js "let requiredMaxBufferSize = 1 << 30"). The MLC
#      attention op's f32 weights buffer is [b, n, s, s] = b*32*2048*2048*4:
#      b3 → 1,610,612,736 (1.5 GiB) EXCEEDS the 1 GiB device limit →
#      createBuffer validation error → invalid buffer → every bindGroup
#      referencing it fails ("[Invalid Buffer] is invalid due to a previous
#      error") → invalid command buffer → submit fails → device destroyed.
#      (GPU was fine: RTX 5070 Ti, 15.4 GB free; the adapter supports 2 GiB,
#      tvmjs just never asks for more.)
#   3. b2/2048 = byte-identical workspace to the PROVEN 1024/b8 build: every
#      buffer scaling with b*s² is the same size (mask grid 32,768; qk^t f16
#      b*32*s²*2 = 536,870,912; attn f32 b*32*s²*4 = 1,073,741,824 — exactly
#      the 1 GiB limit, the same number that worked at 1024/b8) and the
#      hidden-states buffers are smaller. No shim, no device-limit hacks.
#
# web-llm's EmbeddingPipeline auto-chunks input batches by the wasm metadata
# max_batch_size, so app-side batches of any size still work, just processed
# in groups of 2 (the app embeds per-image metadata — mostly batch 1-2).
#
# Same env/sync pattern as build-webgpu-2048-b3.sh. Compile-only: the clean
# .bc rebuild is done by rebuild-clean.sh (COMPILE_SCRIPT=this script), which
# reverts the debug instrumentation, verifies the tvm-ffi b2c7712d pin, and
# rebuilds both web runtimes BEFORE this script runs.
#
# Usage: COMPILE_SCRIPT=build-webgpu-2048-b2.sh bash scripts/rebuild-clean.sh
set -euo pipefail
VENV=/home/ksara/mlc-venv
B4DIR=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC-b4
B2DIR=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC-b2
CONFIG=$B2DIR/mlc-chat-config.json
OUT=/home/ksara/dist/libs/qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu.wasm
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

# Batch-2 config: copy the batch-4 config dir, drop max_batch_size 4 -> 2.
rm -rf "$B2DIR"
cp -r "$B4DIR" "$B2DIR"
sed -i 's/"max_batch_size": 4/"max_batch_size": 2/' "$CONFIG"
grep -o '"max_batch_size": [0-9]*' "$CONFIG" | head -1

source "$EMSDK/emsdk_env.sh" >/dev/null
export MLC_LLM_SOURCE_DIR="$MLC_LLM_SRC"
export TVM_SOURCE_DIR="$MLC_LLM_SRC/3rdparty/tvm"
# tvm.support.emcc.find_wasm_lib anchors on TVM_HOME (NOT TVM_SOURCE_DIR).
export TVM_HOME="$TVM_SOURCE_DIR"

"$VENV/bin/python" -m mlc_llm compile "$CONFIG" \
  --device webgpu \
  -o "$OUT" 2>&1 | tee /home/ksara/compile-webgpu-2048-b2.log
echo "COMPILE_EXIT=${PIPESTATUS[0]}"

echo "==> verify metadata"
"$VENV/bin/python" "$WIN/scripts/verify-wasm-meta.py" "$OUT" --ctx 2048 --batch 2

echo "==> copy to Windows dist"
cp "$OUT" "$WIN/dist/libs/"
md5sum "$OUT"
echo "B2_BUILD_DONE"
