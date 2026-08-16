#!/bin/bash
# Signature-level export comparison between our compiled lib and web-llm
# 0.2.84's own prebuilt arctic wasm (the empirical host contract).
# Usage: wsl bash /mnt/c/Projects/Qwen3-Embedding-WebLLM/scripts/diff-exports.sh
# All state in /tmp of the SAME wsl invocation — /tmp is wiped between calls.

WASM_DIS=/home/ksara/emsdk/upstream/bin/wasm-dis
OURS=/mnt/c/Projects/Qwen3-Embedding-WebLLM/dist/libs/qwen3-embedding-4b-q4f16_1-ctx1024_batch8-webgpu.wasm
ARCTIC=/mnt/c/Projects/Qwen3-Embedding-WebLLM/smoke-test/arctic-reference.wasm

# 1. Disassemble both to /tmp within this single invocation.
"$WASM_DIS" "$OURS"   2>/dev/null > /tmp/ours.wat
"$WASM_DIS" "$ARCTIC" 2>/dev/null > /tmp/arctic.wat
echo "wat lines: ours=$(wc -l < /tmp/ours.wat) arctic=$(wc -l < /tmp/arctic.wat)"

# 2. Export name -> func index.
# Format:  (export "NAME" (func $N))
for side in ours arctic; do
  grep -oE '\(export "[^"]+" \(func \$[0-9]+\)\)' /tmp/$side.wat \
    | sed -E 's/\(export "([^"]+)" \(func \$([0-9]+)\)\)/\1 \2/' | sort -u > /tmp/$side-exp.txt
done
echo "exports: ours=$(wc -l < /tmp/ours-exp.txt) arctic=$(wc -l < /tmp/arctic-exp.txt)"

# 3. Func index -> inline signature (params+results on the same line, else "")
# Format:  (func $N (param $x i32)... (result i32)
# Normalize: drop param NAMES ($x) so signatures compare positionally.
for side in ours arctic; do
  grep -E '^ \(func \$[0-9]+ ' /tmp/$side.wat \
    | sed -E 's/^ \(func \$([0-9]+)( \(param \$[0-9]+ (i32|i64|f32|f64|v128|externref|funcref))* (result (i32|i64|f32|f64|v128|externref|funcref))*( \(|\)$)/\1|\2\3/' \
    | awk -F'|' '{ print $1, $2 }' > /tmp/$side-funcs.txt
done
echo "funcs with inline sigs: ours=$(wc -l < /tmp/ours-funcs.txt) arctic=$(wc -l < /tmp/arctic-funcs.txt)"

# 4. Compare signatures of shared exports.
join <(sort -k1,1 /tmp/ours-exp.txt) <(sort -k1,1 /tmp/arctic-exp.txt) > /tmp/shared.txt
echo ""
echo "=== SHARED exports with DIFFERENT inline signatures ==="
n=0
while read -r name ourF arcF; do
  oSig=$(grep -E "^$ourF " /tmp/ours-funcs.txt | awk '{ $1=""; print }')
  aSig=$(grep -E "^$arcF " /tmp/arctic-funcs.txt | awk '{ $1=""; print }')
  if [ "$oSig" != "$aSig" ]; then
    n=$((n+1))
    echo "$name (func#$ourF vs #$arcF)"
    echo "  ours  :$oSig"
    echo "  arctic:$aSig"
  fi
done < /tmp/shared.txt
[ "$n" = 0 ] && echo "(none with inline sigs — others have params on following lines)"

echo ""
echo "=== IN ARCTIC ONLY (our wasm lacks the export) ==="
comm -13 <(cut -d' ' -f1 /tmp/ours-exp.txt | sort) <(cut -d' ' -f1 /tmp/arctic-exp.txt | sort)
echo "=== IN OURS ONLY (arctic lacks the export) ==="
comm -23 <(cut -d' ' -f1 /tmp/ours-exp.txt | sort) <(cut -d' ' -f1 /tmp/arctic-exp.txt | sort)
