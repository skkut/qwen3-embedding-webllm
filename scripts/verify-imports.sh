#!/bin/bash
# Verify the REBUILT wasm's import set: GetCustomAllocator must be GONE,
# and the env import names must match web-llm 0.2.84's host contract.
set -u
NEW=/home/ksara/dist/libs/qwen3-embedding-4b-q4f16_1-ctx1024_batch8-webgpu.wasm
ARCTIC=/mnt/c/Projects/AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/arctic-reference.wasm

WASM_DIS=$(which wasm-dis 2>/dev/null)
if [ -z "$WASM_DIS" ]; then
  WASM_DIS=$(find /home/ksara -name wasm-dis -not -path "*/node_modules/*" 2>/dev/null | head -1)
fi
echo "wasm-dis: ${WASM_DIS:-NOT FOUND}"
[ -z "$WASM_DIS" ] && exit 1

"$WASM_DIS" "$NEW" -o /home/ksara/new.wat
echo ""
echo "=== [NEW wasm] env+wasm imports (excl. wasi) ==="
grep 'import "' /home/ksara/new.wat | grep -v 'wasi_snapshot_preview1'
echo ""
echo "=== GetCustomAllocator in new wasm? (want: nothing) ==="
grep -c "GetCustomAllocator" /home/ksara/new.wat || echo "  (none - good)"
echo ""
echo "=== [ARCTIC reference] env+wasm imports (excl. wasi) ==="
if [ -f "$ARCTIC" ]; then
  "$WASM_DIS" "$ARCTIC" -o /home/ksara/arctic.wat
  grep 'import "' /home/ksara/arctic.wat | grep -v 'wasi_snapshot_preview1'
else
  echo "  (arctic-reference.wasm not found at expected path)"
fi
