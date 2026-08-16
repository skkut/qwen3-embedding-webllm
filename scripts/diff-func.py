#!/usr/bin/env python3
"""Extract func $1288 (closure body) from baseline.wat and r2c.wat, diff them.

Also extract funcs $874 (VM dispatcher) and the shim funcs $1679/$1683 to
confirm the "identical layout" assumption. Print unified diff.
"""
import difflib
import re

def extract_func(src, fid):
    m = re.search(rf"\(func \${fid}\b", src)
    if not m:
        return None
    start = m.start()
    # function body ends at the matching close paren of "(func ...)" at top level
    depth = 0
    i = src.index("(", start)
    j = i
    while j < len(src):
        if src[j] == "(":
            depth += 1
        elif src[j] == ")":
            depth -= 1
            if depth == 0:
                return src[i:j + 1]
        j += 1
    return None

paths = ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]
srcs = {p: open(p, encoding="utf-8").read() for p in paths}

for fid in (1288, 874):
    a = extract_func(srcs[paths[0]], fid)
    b = extract_func(srcs[paths[1]], fid)
    print(f"=== func ${fid} ===")
    print(f"  baseline: {len(a) if a else None} chars, r2c: {len(b) if b else None} chars")
    if a and b:
        if a == b:
            print("  IDENTICAL")
        else:
            da = a.splitlines()
            db = b.splitlines()
            diff = list(difflib.unified_diff(da, db, "baseline", "r2c", lineterm="", n=1))
            print(f"  diff lines: {len(diff)}")
            for line in diff[:80]:
                print("   " + line)
    print()
