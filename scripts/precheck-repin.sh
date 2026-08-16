#!/bin/bash
set -u
TVMFFI_DIR=/home/ksara/mlc-llm-src/3rdparty/tvm/3rdparty/tvm-ffi
UPSTREAM=/home/ksara/tvm-ffi-upstream
TARGET=b2c7712d1fca9ac591dcaa93af6a2884bbaf6ff9

echo "=== current tvm-ffi commit ==="
cd "$TVMFFI_DIR" && git log --oneline -1
echo ""
echo "=== GetCustomAllocator references in current sources ==="
grep -rln "GetCustomAllocator" "$TVMFFI_DIR/src" "$TVMFFI_DIR/include" 2>/dev/null | head -10
echo ""
echo "=== target commit reachable? (local fetch from upstream clone) ==="
cd "$TVMFFI_DIR" && git fetch "$UPSTREAM" "$TARGET" 2>&1 | tail -2
git cat-file -t "$TARGET" 2>/dev/null || echo "NOT AVAILABLE"
echo ""
echo "=== dac8589 (introducer) and its parent ==="
git log --oneline -1 dac8589 2>/dev/null || echo "dac8589 not fetched"
git log --format='%H %s' -1 "$TARGET" 2>/dev/null
