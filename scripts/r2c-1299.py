#!/usr/bin/env python3
"""Analyze R2c $1299 (shared cold-throw helper) and its callers."""
import re
import sys

wat_path = "/home/ksara/r2c.wat"
lines = open(wat_path, encoding="utf-8").read().split("\n")

# Find func $1299 and print its full body
start = None
for i, l in enumerate(lines):
    if re.match(r"^ \(func \$1299($| )", l):
        start = i
        break
if start is None:
    print("func $1299 NOT FOUND")
    sys.exit(1)

end = start
for j in range(start + 1, len(lines)):
    if re.match(r"^ \(func \$", lines[j]):
        end = j
        break
print(f"== func $1299 lines {start+1}..{end} ==")
print("\n".join(lines[start:min(end, start + 60)]))

# Who calls it
callers = set()
for i, l in enumerate(lines):
    for m in re.finditer(r"call \$1299", l):
        # find enclosing function by scanning backward for " (func $"
        for k in range(i, -1, -1):
            mm = re.match(r"^ \(func \$(\d+)", lines[k])
            if mm:
                callers.add(int(mm.group(1)))
                break
print(f"\n== callers of $1299: {sorted(callers)} ==")
