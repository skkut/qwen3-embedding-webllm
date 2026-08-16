#!/bin/bash
# Inspect a wasm function body: which imports does it call?
# Usage: bash inspect-func.sh <wasm.wat> <v8-function-index>
# (V8 wasm-function[N] counts imports first; wasm-dis names defined funcs from 0.)
set -u
WAT="$1"
FN="$2"   # V8 index, imports included

# count imports to offset the numbering
NIMPORT=$(grep -c '^ (import' "$WAT")
DEFIDX=$((FN - NIMPORT))
echo "imports=$NIMPORT  v8-func[$FN] -> defined func \$$DEFIDX"

# extract the body (a `(func $N` declaration ... closing `)` at line start)
awk -v n="$DEFIDX" '
  $0 ~ "^ \\(func \\$" n "[^0-9]" { f=1 }
  f { print }
  f && /^ \)$/ { exit }
' "$WAT" > /tmp/fnbody.txt
echo "body lines: $(wc -l < /tmp/fnbody.txt)"
echo "--- import calls ---"
grep -oE 'call \$fimport\$[0-9]+' /tmp/fnbody.txt | sort | uniq -c
echo "--- call_indirect ---"
grep -c 'call_indirect' /tmp/fnbody.txt || true
echo "--- body head ---"
head -25 /tmp/fnbody.txt
