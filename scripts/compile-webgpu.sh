#!/bin/bash
# Compile a Qwen3-Embedding build to a webgpu wasm model lib.
# Runs INSIDE WSL2 Ubuntu. Expected runtime: 20-90 min depending on size.
#
# Prereqs (see docs/TOOLCHAIN.md):
#   - mlc-venv (as in convert-weight.sh)
#   - emsdk 3.1.56 at /home/ksara/emsdk (NOT a newer emcc — documented breakage)
#   - mlc-llm source at /home/ksara/mlc-llm-src pinned to the wheel commit
#     (2f78caa4) with submodules (tvm@837cb9de1, tvm-ffi@21e30c3)
#   - web/prep_emcc_deps.sh must have been run once (builds the wasm runtime
#     from emcc/mlc_wasm_runtime.cc into the mlc-llm source tree)
#   - scripts/convert-weight.sh + scripts/gen-config.sh must have run first
#
# Usage:
#   bash scripts/compile-webgpu.sh          # 4B / q4f16_1 / ctx2048 / batch2
#   MODEL_SIZE=8b QUANT=q4f16_1 bash scripts/compile-webgpu.sh
#
# Output: /home/ksara/dist/libs/<model>-<quant>-ctx<ctx>_batch<batch>-webgpu.wasm

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common-env.sh
source "$SCRIPT_DIR/common-env.sh"

VENV=/home/ksara/mlc-venv
CONFIG="$CONFIG_DIR/mlc-chat-config.json"
OUT="$LIB_OUT"
MLC_LLM_SRC=/home/ksara/mlc-llm-src
EMSDK=/home/ksara/emsdk

mkdir -p "$(dirname "$OUT")"

# Sync the patched model defs from the Windows tree into the WSL source tree
# AND the wheel install (mlc-llm is a wheel here, not editable) — otherwise
# the compile silently uses the stale wheel copy. Exactly the three files the
# final 4B b2 build synced (scripts/build-webgpu-2048-b2.sh); the remaining
# dirty file in mlc-llm/ (low_batch_specialization.py) is debug instrumentation.
for rel in \
  python/mlc_llm/model/qwen3/qwen3_model.py \
  python/mlc_llm/model/qwen3/qwen3_loader.py \
  python/mlc_llm/compiler_pass/fuse_add_norm.py; do
  cp "$WIN/mlc-llm/$rel" "$MLC_LLM_SRC/$rel"
  cp "$WIN/mlc-llm/$rel" "$VENV/lib/python3.12/site-packages/${rel#python/}"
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
  -o "$OUT" 2>&1 | tee "/home/ksara/compile-${MODEL_ID}-${QUANT}-ctx${CTX_WINDOW}b${MAX_BATCH}.log"

echo "COMPILE_EXIT=${PIPESTATUS[0]}"

echo "==> verify metadata + debug strings"
"$VENV/bin/python" "$WIN/scripts/verify-wasm-meta.py" "$OUT" --ctx "$CTX_WINDOW" --batch "$MAX_BATCH"
echo "BUILD_DONE ${OUT}"
