#!/usr/bin/env python3
"""Dump exact bytes at the registration pool offsets (247276, 247297, 247312,
247343, 247375, 247403, 247432) from the data segments, to see the exact
strings the registrations reference."""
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

def find_seg(off):
    for so, seg in segs:
        if so <= off < so + len(seg):
            return so, seg
    return None, None

# (pool_off, idx) from the registration call site
pairs = [(247276, 2289), (247297, 2290), (247312, 2291), (247343, 2292),
         (247375, 2293), (247403, 2294), (247432, 2295), (247470, 2296)]

for po, idx in pairs:
    so, seg = find_seg(po)
    if seg is None:
        print(f"idx {idx}: off {po} no segment")
        continue
    rel = po - so
    chunk = seg[rel:rel + 40]
    print(f"idx {idx}: off {po} -> {bytes(chunk)!r}")
