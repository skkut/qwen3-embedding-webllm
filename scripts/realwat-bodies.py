#!/usr/bin/env python3
"""Extract function bodies from the REAL wabt disassembly of the patched wasm."""
import re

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


def show(fidx, max_lines=60):
    b = body_of(fidx)
    print(f"===== func (;{fidx};) =====")
    if not b:
        print("  not found")
        return
    lines = b.split("\n")
    print("\n".join(lines[:min(max_lines, len(lines))]))
    if len(lines) > max_lines:
        print(f"  ... ({len(lines)} lines total)")
        print("\n".join(lines[-8:]))
    print()


for fidx in (322, 25, 885, 888, 893, 895, 1299, 1856, 1859):
    show(fidx, 45)
