#!/bin/bash
set -u
TVMFFI_DIR=/home/ksara/mlc-llm-src/3rdparty/tvm/3rdparty/tvm-ffi
TARGET=b2c7712d1fca9ac591dcaa93af6a2884bbaf6ff9
cd "$TVMFFI_DIR"

echo "=== GetCustomAllocator in target tree? (want: nothing) ==="
git grep -l "GetCustomAllocator" "$TARGET" -- src include 2>/dev/null || echo "  (none — good)"
echo ""
echo "=== files at target vs current (src/ffi) ==="
git ls-tree --name-only "$TARGET" src/ffi/ | head -30
echo "---"
git ls-tree --name-only HEAD src/ffi/ | head -30
echo ""
echo "=== TVMFFIWasmSafeCall / wasm references in target tree ==="
git grep -l "TVMFFIWasmSafeCall" "$TARGET" -- src include 2>/dev/null | head -5
git grep -l "WasmFunctionDeleter" "$TARGET" -- src include 2>/dev/null | head -5
