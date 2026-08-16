#!/usr/bin/env python3
"""Parse the (elem ...) segment: (elem $0 (i32.const OFF) $f1 $f2 ...).
Report table[0..5] and table[2288..2296] mapping + where shims $1679/$1683 sit."""
import re

for path in ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]:
    src = open(path, encoding="utf-8").read()
    print(f"=== {path} ===")
    m = re.search(r"\(elem", src)
    start = m.start()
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
    om = re.search(r"i32\.const (\d+)", seg)
    off = int(om.group(1)) if om else 0
    ids = re.findall(r"\$(\d+)", seg)
    print(f"  offset {off}, entries {len(ids)}, last table idx {off + len(ids) - 1}")
    for idx in (0, 1, 2, 3, 2289, 2290, 2291, 2292, 2293, 2294, 2295, 2296):
        t = idx - off
        if 0 <= t < len(ids):
            print(f"    table[{idx}] -> func ${ids[t]}")
    # where do the shims sit?
    for shim in (1679, 1683, 1288, 874):
        pos = [t for t, fid in enumerate(ids) if int(fid) == shim]
        if pos:
            print(f"    func ${shim} at table[{pos[0] + off}]" + (f" (and {len(pos)-1} more)" if len(pos) > 1 else ""))
