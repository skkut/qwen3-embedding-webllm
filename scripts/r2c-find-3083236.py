#!/usr/bin/env python3
"""Find enclosing functions of 'i32.const 3083236' sites."""
import re

lines = open("/home/ksara/r2c.wat", encoding="utf-8").read().split("\n")

for i, l in enumerate(lines):
    if "i32.const 3083236" not in l:
        continue
    fid = None
    for k in range(i, -1, -1):
        m = re.match(r"^ \(func \$(\d+)", lines[k])
        if m:
            fid = int(m.group(1))
            break
    print(f"line {i + 1}: func ${fid}")
