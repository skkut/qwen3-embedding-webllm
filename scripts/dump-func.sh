#!/bin/bash
# Dump a function body from a wasm-dis .wat dump.
# Usage: dump-func.sh <wat-file> <binaryen-func-index>
# Function bodies are lines starting with " (func $N" at one-space indent.
WAT="$1"
IDX="$2"
START=$(awk -v idx="$IDX" 'index($0, "(func $" idx) == 2 || index($0, "(func $" idx " ") == 2 { print NR; exit }' "$WAT")
if [ -z "$START" ]; then
  echo "func \$$IDX NOT FOUND" >&2
  exit 1
fi
END=$(awk -v s="$START" 'NR > s && index($0, "(func $") == 2 { print NR; exit }' "$WAT")
echo "== func \$$IDX lines $START..$END =="
sed -n "${START},${END}p" "$WAT"
