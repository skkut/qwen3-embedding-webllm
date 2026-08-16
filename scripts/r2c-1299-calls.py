#!/usr/bin/env python3
"""Show the call-$1299 sites with message-construction context in r2c.wat."""
import re

lines = open("/home/ksara/r2c.wat", encoding="utf-8").read().split("\n")

# locate funcs 327/328 ranges
def func_range(fid):
    start = end = None
    for i, l in enumerate(lines):
        if re.match(rf"^ \(func \${fid}($| )", l):
            start = i
            for j in range(i + 1, len(lines)):
                if re.match(r"^ \(func \$", lines[j]):
                    end = j
                    break
            break
    return start, end

s327, e327 = func_range(327)
s328, e328 = func_range(328)
print(f"327: {s327+1}..{e327}  328: {s328+1}..{e328}")

for i, l in enumerate(lines):
    if "call $1299" in l:
        region = "327" if s327 <= i < e327 else ("328" if s328 <= i < e328 else "OTHER")
        print(f"\n=== call at line {i+1} (in func {region}) ===")
        print("\n".join(lines[max(0, i - 45) : i + 3]))
