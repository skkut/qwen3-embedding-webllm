#!/usr/bin/env python3
"""Dump raw bytes around the registration pool offsets (246800..249200) in r2c.wat."""
import re

src = open("/home/ksara/r2c.wat", encoding="utf-8").read()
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

def seg_containing(off):
    for seg_off, seg in segs:
        if seg_off <= off < seg_off + len(seg):
            return seg_off, seg
    return None, None

def dump(off, n=192):
    seg_off, seg = seg_containing(off)
    if seg is None:
        print(f"  {off}: no segment")
        return
    rel = off - seg_off
    chunk = seg[max(0, rel - 16):rel + n]
    start = off - 16
    printable = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
    print(f"  off {off} (seg {seg_off}+{rel}):")
    print(f"    {printable}")

for off in (246800, 247276, 247297, 247312, 247343, 247375):
    dump(off)

# what is the 199115 segment anyway? show its start
seg_off, seg = seg_containing(199115)
print(f"\nsegment at {seg_off} ({len(seg)} bytes) head:")
print("  ", "".join(chr(b) if 32 <= b < 127 else "." for b in seg[:200]))

# find 'prefill' inside that segment
i = seg.find(b"prefill")
while i != -1:
    ctx = seg[max(0, i - 24):i + 32]
    print(f"  'prefill' at seg+{i} (abs {seg_off+i}): ...{''.join(chr(b) if 32 <= b < 127 else '.' for b in ctx)}...")
    i = seg.find(b"prefill", i + 1)
