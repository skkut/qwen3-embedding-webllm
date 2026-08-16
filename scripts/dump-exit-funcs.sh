#!/bin/bash
# Dump exit(1) chain function bodies. Single-pass awk: match def lines by
# FIELD STRUCTURE ("(func $N" = fields 1,2) — no regexes, no shell escaping.
WAT=/home/ksara/new.wat

awk -v targets="1900 1903 1288 874 877 882 884 14" '
BEGIN {
  n = split(targets, t, " ");
  for (i = 1; i <= n; i++) want[t[i]] = 1;
  active = "";
}
/^ \(func / {
  # finalize previous wanted function
  if (active != "") active = "";
  cur = $2;
  sub(/^\$/, "", cur);
  if (cur in want) {
    active = cur;
    defnr[cur] = NR;
    body[cur] = "";
    printf "=== func $%s (wasm-function[%d]) ===\n", cur, cur + 11;
  }
  next;
}
{
  if (active != "") body[active] = body[active] $0 "\n";
}
END {
  n = split(targets, t, " ");
  for (i = 1; i <= n; i++) {
    cur = t[i];
    if (defnr[cur]) {
      printf "=== func $%s body (def at line %d) ===\n%s\n", cur, defnr[cur], body[cur];
    } else {
      printf "=== func $%s NOT FOUND ===\n", cur;
    }
  }
}
' "$WAT"
