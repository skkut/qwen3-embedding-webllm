#!/usr/bin/env python3
"""Locate the VM executable (library bin) inside the model wasm's data segments.

Uses the .wat disassembly (proven approach from pool-raw.py): build an
offset->bytes map from all `(data $N (i32.const OFF) "...")` segments, then
search for the serialized-executable magic and kernel names, and dump raw
context around the hits for manual inspection."""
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
print(f"data segments: {len(segs)}  total bytes: {sum(len(s) for _, s in segs)}")
print(f"offset range: {segs[0][0]} .. {segs[-1][0] + len(segs[-1][1])}")

def find_seg(off):
    for so, seg in segs:
        if so <= off < so + len(seg):
            return so, seg
    return None, None

def dump_ctx(off, n=160):
    so, seg = find_seg(off)
    if seg is None:
        print(f"  off {off}: no segment")
        return
    rel = off - so
    chunk = seg[max(0, rel - 16):rel + n]
    hexs = " ".join(f"{x:02x}" for x in chunk)
    ascii_ = "".join(chr(x) if 32 <= x < 127 else "." for x in chunk)
    print(f"  abs {off} (seg {so}+{rel}):")
    print(f"    hex  : {hexs}")
    print(f"    ascii: {ascii_}")

# search all segments for markers
markers = [b"vmlib", b"VMLIB", b"library_bin", b"fuse_add_norm_prefill",
           b"fuse_add_norm_decode", b"copy_single_page", b"1_plus_one"]
for marker in markers:
    hits = []
    for so, seg in segs:
        start = 0
        while True:
            j = seg.find(marker, start)
            if j == -1:
                break
            hits.append(so + j)
            start = j + 1
    print(f"\n=== {marker!r}: {len(hits)} hits {hits[:12]}{'...' if len(hits) > 12 else ''}")
    for h in hits[:3]:
        dump_ctx(h, 128)
