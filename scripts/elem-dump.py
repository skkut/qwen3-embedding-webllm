#!/usr/bin/env python3
"""Extract the single (elem ...) segment from baseline.wat / r2c.wat.
Report table[0], table[2291], table[2292], table[2293] + neighbors.
Elem may span many lines: "(elem (table $0) (i32.const OFF) func $a $b ...)".
"""
import re

for path in ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]:
    src = open(path, encoding="utf-8").read()
    print(f"=== {path} ===")
    m = re.search(r"\(elem", src)
    if not m:
        print("  no elem segment")
        continue
    start = m.start()
    # find matching close paren (elem ...)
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
    seg = src[start:i + 1]
    line = src[:start].count("\n") + 1
    print(f"  elem at line {line}, {len(seg)} chars")
    # offset
    om = re.search(r"i32\.const (\d+)", seg)
    off = int(om.group(1)) if om else 0
    print(f"  offset {off}")
    ids = re.findall(r"func \$(\d+)", seg)
    print(f"  func count: {len(ids)}")
    print(f"  table[0]      -> func ${ids[0 - off] if off == 0 else '?n/a'}")
    if off == 0:
        for idx in (0, 1, 2, 2289, 2290, 2291, 2292, 2293, 2294):
            if idx < len(ids):
                print(f"    table[{idx}] -> func ${ids[idx]}")
            else:
                print(f"    table[{idx}] -> ??? (len {len(ids)})")
    else:
        for idx in (0, 1, 2, 2289, 2290, 2291, 2292, 2293, 2294):
            t = idx - off
            if 0 <= t < len(ids):
                print(f"    table[{idx}] -> func ${ids[t]}")
    # is 2291 in range?
    if 2291 - off < len(ids):
        pass
