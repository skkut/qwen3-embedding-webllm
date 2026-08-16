#!/usr/bin/env python3
"""Find ALL definitions of func $311 and the registration call site."""
import re

src = open("/home/ksara/base-orig.wat", encoding="utf-8").read()

occ = [m.start() for m in re.finditer(r"\(func \$311", src)]
print(f"occurrences of '(func $311': {occ}")

for start in occ:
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
    print(f"\n=== body at {start} ({len(body)} chars) ===")
    print(body[:4000])
