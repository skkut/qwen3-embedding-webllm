#!/bin/bash
# Print the first N lines of a function body from a wasm-dis .wat dump.
# Usage: dump-func-head.sh <wat-file> <binaryen-func-index> [lines]
WAT="$1"
IDX="$2"
LINES="${3:-40}"
START=$(awk -v idx="$IDX" 'index($0, "(func $" idx) == 2 || index($0, "(func $" idx " ") == 2 { print NR; exit }' "$WAT")
if [ -z "$START" ]; then
  echo "func \$$IDX NOT FOUND" >&2
  exit 1
fi
END=$(awk -v s="$START" 'NR > s && index($0, "(func $") == 2 { print NR; exit }' "$WAT")
echo "== func \$$IDX lines $START..$END =="
sed -n "${START},$((START + LINES))p" "$WAT"
