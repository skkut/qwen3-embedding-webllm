#!/bin/bash
# Print the data-segment string at given linear-memory addresses in a wasm-dis dump.
# Usage: seg-strings.sh <wat-file> <addr> [addr...]
WAT="$1"
shift
for a in "$@"; do
  echo "== addr $a =="
  grep -o "(data [^)]* i32.const $a) \"[^\"]*" "$WAT" | head -3
  echo
done
