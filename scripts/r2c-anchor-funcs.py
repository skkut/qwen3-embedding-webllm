#!/usr/bin/env python3
"""Find enclosing functions of the two '$1+68 = 3083236' error-path stores."""
import re

lines = open("/home/ksara/r2c.wat", encoding="utf-8").read().split("\n")

# precompute function starts (index of " (func $N " lines) in order
func_starts = []
for i, l in enumerate(lines):
    m = re.match(r"^ \(func \$(\d+)", l)
    if m:
        func_starts.append((i, int(m.group(1))))

import bisect

for i, l in enumerate(lines):
    if "offset=68" in l and "i32.const 3083236" in l:
        # enclosing function: last start <= i
        idx = bisect.bisect_right([s for s, _ in func_starts], i) - 1
        fid = func_starts[idx][1] if idx >= 0 else None
        print(f"line {i + 1}: func ${fid}")
        # print context
        print("\n".join(lines[max(0, i - 10) : i + 3]))
        print("---")
