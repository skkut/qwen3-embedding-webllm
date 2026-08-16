#!/usr/bin/env python3
"""Locate a target byte-string in the R2c wasm's data segment and report its
runtime pool address. .wat escapes are decoded byte-accurately so the
reported address equals the runtime memory address the code loads.

Usage: find-pool.py <in.wat> <target-string>
"""
import re
import sys

wat_path, target_s = sys.argv[1], sys.argv[2]
target = target_s.encode("utf-8")
wat = open(wat_path, encoding="utf-8").read()


def unescape(s):
    out = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            n = s[i + 1]
            if n == "x" or (n in "0123456789abcdefABCDEF"):
                out.append(int(s[i + 1 : i + 3], 16))
                i += 3
            elif n == "n":
                out.append(0x0A)
                i += 2
            elif n == "t":
                out.append(0x09)
                i += 2
            elif n == "r":
                out.append(0x0D)
                i += 2
            elif n == '"':
                out.append(0x22)
                i += 2
            elif n == "'":
                out.append(0x27)
                i += 2
            elif n == "\\":
                out.append(0x5C)
                i += 2
            elif n == "u":
                out.extend(chr(int(s[i + 2 : i + 6], 16)).encode("utf-8"))
                i += 6
            else:
                print("unknown esc", n)
                sys.exit(1)
        else:
            out.extend(c.encode("utf-8"))
            i += 1
    return bytes(out)


found = 0
for m in re.finditer(r"\(data[^)]*?\(i32\.const (\d+)\)\s*\"((?:[^\"\\]|\\.)*)\"", wat):
    base = int(m.group(1))
    payload = unescape(m.group(2))
    idx = payload.find(target)
    if idx >= 0:
        found += 1
        print(f"FOUND: addr = {base + idx} (base {base}, off {idx})")
        for t in [b"Expected", b"arguments", b"function_details.h", b"Mismatched"]:
            i2 = payload.find(t)
            if i2 >= 0:
                print(f"  {t.decode()!r} at addr {base + i2}")
if not found:
    print("NOT FOUND")
