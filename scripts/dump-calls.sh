#!/bin/bash
# Dump the region around each call to a given fimport in a given defined func.
# Usage: bash dump-calls.sh <wat> <defined-func-idx> <fimport-id>
set -u
WAT="$1"; FN="$2"; FI="$3"
awk -v n="$FN" '
  $0 ~ "^ \\(func \\$" n "[^0-9]" { f=1 }
  f { print }
  f && /^ \)$/ { exit }
' "$WAT" | grep -n -B6 -A2 "call \$fimport\$$FI"
echo "=== call_indirect sites (func $FN) ==="
awk -v n="$FN" '
  $0 ~ "^ \\(func \\$" n "[^0-9]" { f=1 }
  f { print }
  f && /^ \)$/ { exit }
' "$WAT" | grep -n -B4 "call_indirect"
