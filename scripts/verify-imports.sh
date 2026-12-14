#!/bin/bash
# Historical check for the web-llm 0.2.84 generation: the rebuilt wasm's
# import set should match the host contract and not import GetCustomAllocator.
# For web-llm 0.2.89 check for runtime.TensorAllocWithScope instead
# (docs/WEBLLM-0.2.89-REBUILD.md).
set -u
MLC_HOME="${MLC_HOME:-$HOME}"
NEW="${NEW:-$MLC_HOME/dist/libs/qwen3-embedding-4b-q4f16_1-ctx1024_batch8-webgpu.wasm}"
ARCTIC="${ARCTIC:-}"
WORK="${WORK:-${TMPDIR:-/tmp}}"

WASM_DIS="${WASM_DIS:-$(command -v wasm-dis 2>/dev/null || true)}"
if [ -z "$WASM_DIS" ]; then
  WASM_DIS=$(find "$HOME" "$(dirname "$0")/.." -name wasm-dis -not -path "*/node_modules/*" 2>/dev/null | head -1)
fi
echo "wasm-dis: ${WASM_DIS:-NOT FOUND}"
[ -z "$WASM_DIS" ] && exit 1

"$WASM_DIS" "$NEW" -o "$WORK/new.wat"
echo ""
echo "=== [NEW wasm] env+wasm imports (excl. wasi) ==="
grep 'import "' "$WORK/new.wat" | grep -v 'wasi_snapshot_preview1'
echo ""
echo "=== GetCustomAllocator in new wasm? (want: nothing) ==="
grep -c "GetCustomAllocator" "$WORK/new.wat" || echo "  (none - good)"
echo ""
echo "=== [ARCTIC reference] env+wasm imports (excl. wasi) ==="
if [ -n "$ARCTIC" ] && [ -f "$ARCTIC" ]; then
  "$WASM_DIS" "$ARCTIC" -o "$WORK/arctic.wat"
  grep 'import "' "$WORK/arctic.wat" | grep -v 'wasi_snapshot_preview1'
else
  echo "  (set ARCTIC=/path/to/arctic-reference.wasm to compare)"
fi
