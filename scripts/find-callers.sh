#!/bin/bash
# Identify the entry path: full export list + callers of the exit-chain funcs.
WAT=/home/ksara/new.wat

echo "=== FULL export list ==="
grep -o '(export "[^"]*" (func \$[0-9]*))' "$WAT"
echo ""
echo "=== who calls \$14, \$884, \$1288, \$1903? (enclosing func -> call site) ==="
awk '
/^ \(func / { cur = $2; sub(/^\$/, "", cur); next }
{
  for (i = 1; i <= NF - 1; i++) {
    if ($i == "(call" && $(i+1) ~ /^\$[0-9]+/) {
      t = $(i+1); sub(/^\$/, "", t);
      if (t == "14" || t == "884" || t == "1288" || t == "1903") {
        printf "func $%s calls $%s (line %d)\n", cur, t, NR;
      }
    }
  }
}
' "$WAT"
