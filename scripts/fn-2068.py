#!/usr/bin/env python3
"""Inspect $2068 (called by $2069) and find callers of $2069."""
import re

src = open("/home/ksara/base-orig.wat", encoding="utf-8").read()

def body_of(fidx):
    pat = f"(func ${fidx} "
    start = src.find(pat)
    if start == -1:
        return None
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
    return src[start:i + 1]

b = body_of(2068)
print("=== $2068 ===")
if b:
    print(b[:2500])
else:
    print("not found")

# callers of $2069
callers = []
for m in re.finditer(r"call \$2069\b", src):
    line = src[:m.start()].count("\n") + 1
    callers.append(line)
print(f"\ncallers of $2069 at wat lines: {callers[:20]}")
