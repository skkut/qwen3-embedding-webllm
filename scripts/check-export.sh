#!/bin/bash
# Print the signature of a named export for both wasms.
# Usage: bash check-export.sh <export-name>
set -u
NAME="$1"
WASM_DIS=/home/ksara/emsdk/upstream/bin/wasm-dis
OURS=/mnt/c/Projects/Qwen3-Embedding-WebLLM/dist/libs/qwen3-embedding-4b-q4f16_1-ctx1024_batch8-webgpu.wasm
ARCTIC=/mnt/c/Projects/Qwen3-Embedding-WebLLM/smoke-test/arctic-reference.wasm

for side in ours arctic; do
  [ "$side" = ours ] && W="$OURS" || W="$ARCTIC"
  echo "=== $side: export '$NAME' ==="
  "$WASM_DIS" "$W" 2>/dev/null | grep -E "\(export \"$NAME\" \(func \$" | head -2
  # get the func index from the export, then the declaration
  IDX=$("$WASM_DIS" "$W" 2>/dev/null | grep -E "\(export \"$NAME\" \(func \$" | head -1 | sed -E 's/.*func \$([0-9]+).*/\1/')
  if [ -n "$IDX" ]; then
    "$WASM_DIS" "$W" 2>/dev/null | awk -v n="$IDX" '
      $0 ~ "^ \\(func \\$" n "[^0-9]" { f=1 }
      f { print }
      f && /^ \)$/ { exit }
    ' | head -3
  else
    echo "  (not exported)"
  fi
done
