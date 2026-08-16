#!/usr/bin/env python3
"""Dump strings in the segment at 3081172, region 700..2600 (where the error
branch's constants point), as printable text with offsets."""
import re

WAT = "/home/ksara/base-orig.wat"
src = open(WAT, encoding="utf-8").read()

segs = []
for m in re.finditer(r"\(data (\$\d+) \(i32\.const (\d+)\)\s*\"((?:[^\"\\]|\\.)*)\"\s*\)", src):
    off = int(m.group(2))
    raw = m.group(3)
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == "\\":
            nxt = raw[i + 1]
            if nxt == "t": out += b"\t"; i += 2
            elif nxt == "n": out += b"\n"; i += 2
            elif nxt == "r": out += b"\r"; i += 2
            elif nxt == '"': out += b'"'; i += 2
            elif nxt == "\\": out += b"\\"; i += 2
            elif nxt in "0123456789abcdef":
                out.append(int(raw[i + 1:i + 3], 16)); i += 3
            else: out += b"\\"; i += 1
        else:
            out += c.encode("latin1"); i += 1
    segs.append((off, bytes(out)))
segs.sort()

so = 3081172
for _, seg in segs:
    if so in (0,):
        break
    if seg and so >= 0:
        seg2 = next((s for o, s in segs if o == so), None)
        if seg2 is not None:
            seg = seg2
        break

# just find the segment containing 3081172
target = None
for o, s in segs:
    if o <= so < o + len(s):
        target = s
        break
if target is None:
    print("no segment at 3081172")
else:
    region = target[600:2800]
    # print printable runs with absolute offsets
    out = []
    start = None
    for idx, ch in enumerate(region):
        if 32 <= ch < 127 or ch in (9, 10):
            if start is None:
                start = idx
            out.append(chr(ch))
        else:
            if start is not None:
                print(f"  abs {so+600+start}: {''.join(out)!r}")
                out = []
                start = None
    if start is not None:
        print(f"  abs {so+600+start}: {''.join(out)!r}")
