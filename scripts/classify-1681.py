#!/usr/bin/env python3
"""Classify func $1681 (table[2291]) in both wats: nargs check + key constants.
Also print all shim nargs checks in the 1670-1700 range for context."""
import re

def extract_func(src, fid):
    m = re.search(rf"\(func \${fid}\b", src)
    if not m:
        return None
    i = src.index("(", m.start())
    depth = 0
    j = i
    while j < len(src):
        if src[j] == "(":
            depth += 1
        elif src[j] == ")":
            depth -= 1
            if depth == 0:
                return src[i:j + 1]
        j += 1
    return None

for path in ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]:
    src = open(path, encoding="utf-8").read()
    print(f"=== {path} ===")
    for fid in (1677, 1679, 1681, 1683, 1685):
        body = extract_func(src, fid)
        if not body:
            print(f"  ${fid}: not found")
            continue
        nargs = re.search(r"i32\.ne\s*\(local\.get \$2\)\s*\(i32\.const (\d+)\)", body)
        consts = sorted({int(c) for c in re.findall(r"i32\.const (\d+)", body)})
        big = [c for c in consts if c > 1000][:12]
        print(f"  ${fid}: nargs_check={nargs.group(1) if nargs else '?'}, "
              f"len={len(body)}, big consts: {big}")
