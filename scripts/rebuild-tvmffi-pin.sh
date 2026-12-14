#!/bin/bash
# Rebuild the model wasm with tvm-ffi re-pinned to b2c7712d (the parent of
# dac8589, the commit that introduced the custom-allocator interface whose
# TVMFFIGetCustomAllocator import web-llm 0.2.84's host cannot serve).
#
# Outcome: wasm imports == arctic's import set (no GetCustomAllocator).
# Total runtime ~20-60 min (dominated by the mlc_llm compile). Log: compile-webgpu.log
set -euo pipefail

TVMFFI_DIR=$HOME/mlc-llm-src/3rdparty/tvm/3rdparty/tvm-ffi
TARGET=b2c7712d1fca9ac591dcaa93af6a2884bbaf6ff9
MLC_LLM_SRC=$HOME/mlc-llm-src
EMSDK=$HOME/emsdk

echo "==> [1/4] re-pin tvm-ffi submodule to $TARGET"
cd "$TVMFFI_DIR"
git checkout "$TARGET"
git log --oneline -1
if git grep -l "GetCustomAllocator" HEAD -- src include >/dev/null 2>&1; then
  echo "ERROR: GetCustomAllocator still present at $TARGET — aborting"
  exit 1
fi
echo "  (no GetCustomAllocator in tree — good)"

echo "==> [2/4] rebuild mlc-llm web runtime (web && make)"
source "$EMSDK/emsdk_env.sh" >/dev/null
export MLC_LLM_SOURCE_DIR="$MLC_LLM_SRC"
export TVM_SOURCE_DIR="$MLC_LLM_SRC/3rdparty/tvm"
export TVM_HOME="$TVM_SOURCE_DIR"
cd "$MLC_LLM_SRC/web"
make 2>&1 | tail -5

echo "==> [3/4] rebuild tvm web runtime (wasm_runtime.bc)"
cd "$TVM_SOURCE_DIR/web"
make 2>&1 | tail -5

echo "==> [4/4] recompile the model lib (20-60 min)"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
bash "$SCRIPT_DIR/compile-webgpu.sh"

echo "REBUILD_DONE"
ls -la $HOME/dist/libs/
