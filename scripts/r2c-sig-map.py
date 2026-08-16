#!/usr/bin/env python3
"""Map each unpack_call throw site (loads pool 35290) to its enclosing func and
the signature string address it loads (the i32.const immediately above)."""
import re

lines = open("/home/ksara/r2c.wat", encoding="utf-8").read().split("\n")

func_start = {}
for i, l in enumerate(lines):
    m = re.match(r"^ \(func \$(\d+)", l)
    if m:
        func_start[int(m.group(1))] = i

for i, l in enumerate(lines):
    if "i32.const 35290" not in l:
        continue
    # enclosing func
    fid = None
    for k in range(i, -1, -1):
        m = re.match(r"^ \(func \$(\d+)", lines[k])
        if m:
            fid = int(m.group(1))
            break
    # sig: last i32.const (non-35290, non-219) within 40 lines above
    sig = None
    for k in range(i - 1, max(i - 40, 0), -1):
        for m in re.finditer(r"i32\.const (\d+)", lines[k]):
            v = int(m.group(1))
            if v not in (35290, 219, 12):
                sig = v
    print(f"line {i+1}  func ${fid}  sig_addr {sig}")
