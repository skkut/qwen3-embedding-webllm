#!/usr/bin/env python3
"""Confirm the offset-0 failure mechanism: $2069's call_indirect (emscripten
internal dispatch, absolute index) and the start-fn registration shape."""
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


b = body_of(2069)
print("=== $2069 call_indirect sites ===")
if b:
    lines = b.split("\n")
    for n, ln in enumerate(lines):
        if "call_indirect" in ln:
            lo = max(0, n - 4)
            hi = min(len(lines), n + 5)
            print(f"--- $2069 line {n} ---")
            print("\n".join(lines[lo:hi]))
            print()

m = re.search(r"\(start \$(\d+)\)", src)
print(f"start function: ${m.group(1) if m else '?'}")
sf = body_of(int(m.group(1))) if m else None
if sf:
    regs = list(re.finditer(r"call \$311", sf))
    print(f"registration call sites in start fn: {len(regs)}")
    for r in regs[:6]:
        chunk = sf[max(0, r.start() - 170):r.end() + 10]
        print("   ", " ".join(chunk.split())[:230])
    if len(regs) > 6:
        print("   ...")
    for r in regs[-4:]:
        chunk = sf[max(0, r.start() - 170):r.end() + 10]
        print("   ", " ".join(chunk.split())[:230])
