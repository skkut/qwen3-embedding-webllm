#!/usr/bin/env python3
"""Dump the error strings referenced by $1288's error branch (abs offsets
3083236/3083216/3081968) and the region around them."""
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

for off in (3081968, 3083216, 3083236):
    so, seg = find_seg(off)
    if seg is None:
        print(f"off {off}: no segment")
        continue
    rel = off - so
    # NUL-terminated string
    end = seg.find(b"\0", rel)
    if end == -1:
        end = min(rel + 200, len(seg))
    s = seg[rel:end]
    print(f"off {off} (seg {so}+{rel}): {s!r}")
    print(f"  ascii: {s.decode('latin1', errors='replace')!r}")
