#!/usr/bin/env python3
"""For each site loading the R2c unpack_call message addr (35290), print the
enclosing function head + the throw-block context."""
import re

lines = open("/home/ksara/r2c.wat", encoding="utf-8").read().split("\n")

# find all lines with the const, map to enclosing func
sites = []
for i, l in enumerate(lines):
    if "i32.const 35290" in l:
        fid = None
        for k in range(i, -1, -1):
            m = re.match(r"^ \(func \$(\d+)", lines[k])
            if m:
                fid = int(m.group(1))
                break
        sites.append((i, fid))

# find func ranges
func_lines = {}
for i, l in enumerate(lines):
    m = re.match(r"^ \(func \$(\d+)( |$)", l)
    if m:
        func_lines[int(m.group(1))] = i

seen = {}
for i, fid in sites:
    if fid in seen:
        continue
    seen[fid] = True
    start = func_lines[fid]
    print(f"\n===== func ${fid} (throw site at line {i+1}) =====")
    print("\n".join(lines[start : start + 14]))
    print(f"  ... [throw context lines {i-8}..{i+4}]:")
    print("\n".join(lines[i - 8 : i + 4]))
