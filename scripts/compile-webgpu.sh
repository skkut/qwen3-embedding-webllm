#!/bin/bash
# Compile Qwen3-Embedding-4B to a webgpu wasm model lib.
# Runs INSIDE WSL2 Ubuntu. Expected runtime: 20-60 min for a 4B model.
#
# Prereqs (see docs/TOOLCHAIN.md):
#   - mlc-venv (as in convert-weight.sh)
#   - emsdk 3.1.56 at /home/ksara/emsdk (NOT a newer emcc — documented breakage)
#   - mlc-llm source at /home/ksara/mlc-llm-src pinned to the wheel commit
#     (2f78caa4) with submodules (tvm@837cb9de1, tvm-ffi@21e30c3, ...)
#   - web/prep_emcc_deps.sh must have been run once (builds the wasm runtime
#     from emcc/mlc_wasm_runtime.cc into the mlc-llm source tree)

set -euo pipefail
VENV=/home/ksara/mlc-venv
CONFIG=/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC/mlc-chat-config.json
OUT=/home/ksara/dist/libs/qwen3-embedding-4b-q4f16_1-ctx1024_batch8-webgpu.wasm
MLC_LLM_SRC=/home/ksara/mlc-llm-src
EMSDK=/home/ksara/emsdk

mkdir -p "$(dirname "$OUT")"

# Sync patched model defs from the source tree into the venv. mlc-llm is
# installed from a WHEEL in this venv (not editable), so model patches live
# in the source tree (patches/apply-qwen3-prefill-patch.py) and must be
# copied over or the compile silently uses the stale wheel copy.
SYNC_FILES=(
  "$MLC_LLM_SRC/python/mlc_llm/model/qwen3/qwen3_model.py"
)
for f in "${SYNC_FILES[@]}"; do
  # rel is relative to <src>/python/, i.e. already relative to site-packages/
  # (which holds the mlc_llm package dir directly). Do NOT add another
  # mlc_llm/ segment here.
  rel="${f#"$MLC_LLM_SRC/python/"}"
  cp "$f" "$VENV/lib/python3.12/site-packages/$rel"
  echo "synced $rel"
done

# Activate emsdk + point mlc-llm at its source tree for the wasm runtime pieces.
source "$EMSDK/emsdk_env.sh" >/dev/null
export MLC_LLM_SOURCE_DIR="$MLC_LLM_SRC"
export TVM_SOURCE_DIR="$MLC_LLM_SRC/3rdparty/tvm"
# tvm.support.emcc.find_wasm_lib anchors on TVM_HOME (NOT TVM_SOURCE_DIR) for
# web/dist/wasm/*.bc — without it the search falls back to the site-packages
# relative path and fails with "Cannot find wasm_runtime.bc".
export TVM_HOME="$TVM_SOURCE_DIR"

"$VENV/bin/python" -m mlc_llm compile "$CONFIG" \
  --device webgpu \
  -o "$OUT" 2>&1 | tee /home/ksara/compile-webgpu.log

echo "COMPILE_EXIT=${PIPESTATUS[0]}"
