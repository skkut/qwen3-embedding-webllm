#!/usr/bin/env python3
"""Print FULL bodies of failing-path funcs + all call sites of 1299."""
import re, sys

src = open("/home/ksara/regidx.wat", encoding="utf-8").read()


def body_of(fidx):
    pat = f"(func (;{fidx};) "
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


which = [int(a) for a in sys.argv[1:]] if len(sys.argv) > 1 else [1299, 885]
for fidx in which:
    b = body_of(fidx)
    print(f"===== func (;{fidx};) — {b.count(chr(10)) + 1} lines =====" if b else f"===== func (;{fidx};) NOT FOUND =====")
    if b:
        print(b)
