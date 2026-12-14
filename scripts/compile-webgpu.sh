#!/bin/bash
# Compile a Qwen3-Embedding build to a webgpu wasm model lib (web-llm 0.2.84
# generation). Runs INSIDE WSL2 Ubuntu. For web-llm 0.2.89 use
# scripts/compile-webgpu-v087.sh instead.
#
# Prereqs (see docs/TOOLCHAIN.md):
#   - $MLC_VENV (as in convert-weight.sh)
#   - emsdk 3.1.56 at $EMSDK (NOT a newer emcc — documented breakage)
#   - mlc-llm source at $MLC_LLM_SRC pinned to the wheel commit (2f78caa4)
#     with submodules (tvm@837cb9de1, tvm-ffi@b2c7712d)
#   - web/prep_emcc_deps.sh must have been run once (builds the wasm runtime
#     into the mlc-llm source tree)
#   - scripts/convert-weight.sh + scripts/gen-config.sh must have run first
#
# Usage:
#   bash scripts/compile-webgpu.sh          # 4B / q4f16_1 / ctx2048 / batch2
#   MODEL_SIZE=8b QUANT=q4f16_1 bash scripts/compile-webgpu.sh
#
# Output: $LIB_OUT (default $MLC_HOME/dist/libs/<model>-<quant>-ctx<ctx>_batch<batch>-webgpu.wasm)

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common-env.sh
source "$SCRIPT_DIR/common-env.sh"

CONFIG="$CONFIG_DIR/mlc-chat-config.json"
OUT="$LIB_OUT"
SITE="$("$MLC_VENV/bin/python" -c 'import site; print(site.getsitepackages()[0])')"

mkdir -p "$(dirname "$OUT")" "$LOG_DIR"

# Sync the patched model defs into the WSL source tree AND the wheel install
# (mlc-llm is a wheel here, not editable) — otherwise the compile silently
# uses the stale wheel copy. Prefer a patched checkout in the repo's
# gitignored mlc-llm/ folder when present, otherwise use the already-patched
# $MLC_LLM_SRC tree.
if [ -f "$WIN/mlc-llm/python/mlc_llm/model/qwen3/qwen3_model.py" ]; then
  SRC_TREE="$WIN/mlc-llm"
else
  SRC_TREE="$MLC_LLM_SRC"
fi
for rel in \
  python/mlc_llm/model/qwen3/qwen3_model.py \
  python/mlc_llm/model/qwen3/qwen3_loader.py \
  python/mlc_llm/compiler_pass/fuse_add_norm.py; do
  if [ "$SRC_TREE" != "$MLC_LLM_SRC" ]; then
    cp "$SRC_TREE/$rel" "$MLC_LLM_SRC/$rel"
  fi
  cp "$SRC_TREE/$rel" "$SITE/${rel#python/}"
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

"$MLC_VENV/bin/python" -m mlc_llm compile "$CONFIG" \
  --device webgpu \
  -o "$OUT" 2>&1 | tee "$LOG_DIR/compile-${MODEL_ID}-${QUANT}-ctx${CTX_WINDOW}b${MAX_BATCH}.log"

echo "COMPILE_EXIT=${PIPESTATUS[0]}"

echo "==> verify metadata + debug strings"
"$MLC_VENV/bin/python" "$WIN/scripts/verify-wasm-meta.py" "$OUT" --ctx "$CTX_WINDOW" --batch "$MAX_BATCH"
echo "BUILD_DONE ${OUT}"
