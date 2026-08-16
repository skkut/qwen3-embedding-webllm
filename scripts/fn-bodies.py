#!/usr/bin/env python3
"""Print the bodies of specific functions from the wat (by index)."""
import re
import sys

src = open("/home/ksara/base-orig.wat", encoding="utf-8").read()
for fidx in (11, 1853, 2069):
    pat = f"(func ${fidx} "
    start = src.find(pat)
    if start == -1:
        print(f"${fidx}: not found")
        continue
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
    body = src[start:i + 1]
    print(f"=== ${fidx} ({len(body)} chars) ===")
    # header + first 40 lines
    lines = body.split("\n")
    print("\n".join(lines[:min(40, len(lines))]))
    print("  ...")
    print("\n".join(lines[-12:]))
    print()
