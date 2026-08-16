#!/usr/bin/env python3
"""Resolve wasm memory addresses -> strings via the data section segment map.

Usage: resolve-strings.py <in.wasm> <addr>...   (addresses in decimal or 0x hex)
Also prints the full segment list so the layout is visible.
"""
import sys

path = sys.argv[1]
addrs = [int(a, 0) for a in sys.argv[2:]]
data = open(path, "rb").read()


def uleb(d, p):
    v = 0
    sh = 0
    while True:
        b = d[p]
        p += 1
        v |= (b & 0x7F) << sh
        sh += 7
        if not (b & 0x80):
            return v, p


def cstr(d, p, limit=256):
    out = b""
    for _ in range(limit):
        b = d[p]
        if b == 0:
            return out
        out += bytes([b])
        p += 1
    return out + b"..."

pos = 8
segs = []
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, size_end = uleb(data, pos)
    payload = size_end
    if sid == 11:  # data section
        cnt, p = uleb(data, payload)
        print(f"data segments: {cnt}")
        for i in range(cnt):
            mi, p = uleb(data, p)
            e = data[p]
            p += 1
            if e == 0x41:
                addr, p = uleb(data, p)
                assert data[p] == 0x0B
                p += 1
            else:
                addr = None
                while data[p] != 0x0B:
                    p += 1
                p += 1
            sz, p = uleb(data, p)
            seg_file = p
            segs.append((addr, sz, seg_file))
            print(f"  seg{i}: addr={addr if addr is None else hex(addr)} "
                  f"size={sz} file=0x{seg_file:x}")
            p += sz
        break
    pos = payload + size

if not segs:
    sys.exit("no data section found")


def read_at(addr, n=256):
    for (sa, sz, sf) in segs:
        if sa is not None and sa <= addr < sa + sz:
            off = addr - sa
            return data[sf + off : sf + off + n]
    return None


for a in addrs:
    blob = read_at(a, 300)
    if blob is None:
        print(f"addr {hex(a)}: NOT in any data segment")
        continue
    s = cstr(blob, 0, 300)
    printable = "".join(chr(c) if 32 <= c < 127 else "." for c in s[:80])
    print(f"addr {hex(a)}: [{len(s)}B] {printable!r}")

# also dump raw bytes at 185472 for context
for a in (0x2D480, 0x2D480 - 0x40, 0x2D480 + 0x40):
    blob = read_at(a, 0x80)
    if blob:
        print(f"\nraw @ {hex(a)}: {blob.hex(' ')}")
