#!/usr/bin/env python3
"""Histogram of shim nargs-check values: pattern
   (i32.ne
    (local.get $2)
    (i32.const N)
   )
which is the head of every ffi packed-call shim.
"""
import re
import sys

src = open("/home/ksara/r2c.wat", encoding="utf-8").read()
pat = re.compile(r"\(i32\.ne\s*\(local\.get \$2\)\s*\(i32\.const (\d+)\)\s*\)")
from collections import Counter
c = Counter(pat.findall(src))
print("nargs-check values (value: count):")
for v, n in c.most_common(20):
    print(f"  {v}: {n}")

# list function ids with nargs==5 checks
print("\nshims with nargs==5:")
for m in pat.finditer(src):
    if m.group(1) == "5":
        line_no = src[: m.start()].count("\n") + 1
        # find enclosing func
        fm = re.search(r"\(func \$(\d+)", src[: m.start()][-200:])
        func = fm.group(1) if fm else "?"
        print(f"  line {line_no} func ${func}")
