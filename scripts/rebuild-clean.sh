#!/bin/bash
# Clean rebuild: strip leftover debug instrumentation from the wasm runtime
# and recompile the model lib.
#
# The debug era patched TWO trees with fprintf logging:
#   - tvm-ffi's src/ffi/extra/library_module.cc ([LM] / [LM-CALL] ... per VM
#     call — the 27,800+ line flood), and
#   - tvm's src/runtime/vm/vm.cc + executable.cc ([VM-CALL] / [VM-INVOKE] /
#     [EXEC] — per dispatch, equally verbose during prefill).
# Both compile into the web runtimes (.bc) and ship inside EVERY wasm. This
# script:
#   1. reverts both files to HEAD (saved under patches/)
#   2. verifies the tvm-ffi pin is still b2c7712d (landmine 7)
#   3. rebuilds both web runtimes (.bc)
#   4. recompiles the model lib (default build-webgpu-real.sh; pass
#      COMPILE_SCRIPT=build-webgpu-2048.sh to rebuild the 2048-context lib)
#
# Usage: wsl -e bash /mnt/c/Projects/Qwen3-Embedding-WebLLM/scripts/rebuild-clean.sh
set -euo pipefail

TVM_DIR=/home/ksara/mlc-llm-src/3rdparty/tvm
TVMFFI_DIR=$TVM_DIR/3rdparty/tvm-ffi
MLC_LLM_SRC=/home/ksara/mlc-llm-src
EMSDK=/home/ksara/emsdk
WIN=/mnt/c/Projects/Qwen3-Embedding-WebLLM
TARGET=b2c7712d1fca9ac591dcaa93af6a2884bbaf6ff9
COMPILE_SCRIPT="${COMPILE_SCRIPT:-build-webgpu-real.sh}"

echo "==> [1/5] save + revert debug logging (tvm-ffi library_module.cc + tvm vm.cc/executable.cc)"
mkdir -p "$WIN/patches"
for f in src/ffi/extra/library_module.cc; do
  cd "$TVMFFI_DIR"
  if git diff --quiet -- "$f"; then
    echo "  $f: clean already"
  else
    git diff "$f" > "$WIN/patches/$(basename "$(dirname "$f")")-$(basename "$f").patch"
    git checkout -- "$f"
    echo "  saved -> $WIN/patches/$(basename "$f").patch"
  fi
  if grep -q "LM-CALL\|LM-INVOKE" "$f"; then
    echo "ERROR: debug strings still present in $f — aborting"
    exit 1
  fi
done
for f in src/runtime/vm/vm.cc src/runtime/vm/executable.cc; do
  cd "$TVM_DIR"
  if git diff --quiet -- "$f"; then
    echo "  $f: clean already"
  else
    git diff "$f" > "$WIN/patches/tvm-$(basename "$f").patch"
    git checkout -- "$f"
    echo "  saved -> $WIN/patches/tvm-$(basename "$f").patch"
  fi
  if grep -q "VM-CALL\|VM-INVOKE\|\[EXEC\]" "$f"; then
    echo "ERROR: debug strings still present in $f — aborting"
    exit 1
  fi
done

echo "==> [2/5] verify tvm-ffi pin is $TARGET"
cd "$TVMFFI_DIR"   # the revert loop above left cwd in $TVM_DIR — check the RIGHT repo
git log --oneline -1
if [ "$(git rev-parse HEAD)" != "$TARGET" ]; then
  echo "ERROR: pin drifted — run rebuild-tvmffi-pin.sh first"
  exit 1
fi
if git grep -l "GetCustomAllocator" HEAD -- src include >/dev/null 2>&1; then
  echo "ERROR: GetCustomAllocator present — aborting"
  exit 1
fi

echo "==> [3/5] rebuild mlc-llm web runtime"
source "$EMSDK/emsdk_env.sh" >/dev/null
export MLC_LLM_SOURCE_DIR="$MLC_LLM_SRC"
export TVM_SOURCE_DIR="$MLC_LLM_SRC/3rdparty/tvm"
export TVM_HOME="$TVM_SOURCE_DIR"
cd "$MLC_LLM_SRC/web"
make 2>&1 | tail -3

echo "==> [4/5] rebuild tvm web runtime (wasm_runtime.bc)"
cd "$TVM_SOURCE_DIR/web"
make 2>&1 | tail -3

echo "==> [5/5] recompile the model lib ($COMPILE_SCRIPT)"
bash "$WIN/scripts/$COMPILE_SCRIPT"

echo "REBUILD_CLEAN_DONE"
