#!/usr/bin/env python3
"""Inspect arctic.wat: table decl, elem segment(s) offset/count, and the
closure dispatch pattern (call_indirect with i32.load offset=32) — compare
with the qwen build's elem offset (1) and dispatch."""
import re

src = open("/home/ksara/arctic.wat", encoding="utf-8").read()

print("=== table decls ===")
for m in re.finditer(r"\(table[^\n]*", src):
    print(" ", m.group(0)[:120])

print("\n=== elem segments ===")
for m in re.finditer(r"\(elem", src):
    start = m.start()
    seg = src[start:start + 200].split("\n")[0]
    print(" ", seg[:160])
    # count entries if this is the big one
    depth = 0
    i = start
    while i < len(src):
        if src[i] == "(":
            depth += 1
        elif src[i] == ")":
            depth -= 1
            if depth == 0:
                break
        i += 1
    seg_all = src[start:i + 1]
    om = re.search(r"i32\.const (\d+)", seg_all)
    off = int(om.group(1)) if om else -1
    ids = re.findall(r"\$(\d+)", seg_all)
    print(f"    offset={off} entries={len(ids)}")
    break  # just the first

print("\n=== call_indirect with i32.load offset=32 (closure dispatch) ===")
pat = re.compile(r"\(call_indirect \(type \$\d+\)\s*\(i32\.const 0\)\s*\(i32\.load[^\n]*\(local\.get \$[^)]*\)\)[^\n]*\(local\.get \$[^)]*\)\s*\(i32\.load offset=32")
hits = 0
for m in pat.finditer(src):
    hits += 1
    if hits <= 3:
        line = src[:m.start()].count("\n") + 1
        print(f"  at line {line}: {m.group(0)[:200]}")
print(f"  total closure-dispatch sites: {hits}")

print("\n=== call_indirect sites (any) sample ===")
n = 0
for m in re.finditer(r"\(call_indirect \(type \$\d+\)", src):
    n += 1
print(f"  total call_indirect: {n}")
