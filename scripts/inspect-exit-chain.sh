#!/bin/bash
# Inspect the exit(1) call chain in the rebuilt wasm's wat dump.
WAT=/home/ksara/new.wat

echo "=== exports (name -> func index) ==="
grep -o '(export "[^"]*" (func \$[0-9]*))' "$WAT" | head -50

echo ""
echo "=== func \$1900 (wasm-function[1911] = proc_exit caller) — first 25 lines ==="
awk '/^\(func \$1900 /,/^\)$/' "$WAT" | head -25

echo ""
echo "=== func \$1903 (wasm-function[1914] = exit() caller) — first 25 lines ==="
awk '/^\(func \$1903 /,/^\)$/' "$WAT" | head -25

echo ""
echo "=== func \$1288 (wasm-function[1299]) — first 15 lines ==="
awk '/^\(func \$1288 /,/^\)$/' "$WAT" | head -15

echo ""
echo "=== func \$14 (wasm-function[25], the export wrapper) — first 10 lines ==="
awk '/^\(func \$14 /,/^\)$/' "$WAT" | head -10
