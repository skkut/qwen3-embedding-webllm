#!/usr/bin/env python3
"""Find a call inside a function with context: r2c-find-call.py <wat> <fid> <callee> [context-lines]"""
import re
import sys

wat_path, fid, callee = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
ctx = int(sys.argv[4]) if len(sys.argv) > 4 else 60
lines = open(wat_path, encoding="utf-8").read().split("\n")

s = e = None
for i, l in enumerate(lines):
    if re.match(rf"^ \(func \${fid}($| )", l):
        s = i
        for j in range(i + 1, len(lines)):
            if re.match(r"^ \(func \$", lines[j]):
                e = j
                break
        break
if s is None:
    print(f"func ${fid} NOT FOUND")
    sys.exit(1)
print(f"func ${fid}: lines {s + 1}..{e}")

for i in range(s, e):
    if f"call ${callee}" in lines[i]:
        print(f"\n=== call ${callee} at line {i + 1}, context {ctx} lines ===")
        print("\n".join(lines[max(s, i - ctx) : i + 2]))
