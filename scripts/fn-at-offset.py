#!/usr/bin/env python3
"""Map raw file offsets to function (body) indices and print a window around them.

Usage: fn-at-offset.py <in.wasm> <fileoffset-hex...>
"""
import sys

data = open(sys.argv[1], "rb").read()
targets = [int(a, 16) if a.lower().startswith("0x") else int(a) for a in sys.argv[2:]]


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


# walk to the code section (id 10)
pos = 8
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, size_end = uleb(data, pos)
    if sid == 10:
        break
    pos = size_end + size
code_payload = size_end
cnt, p = uleb(data, code_payload)

bodies = []  # (start, end) file offsets
for bi in range(cnt):
    bs, p = uleb(data, p)
    bodies.append((p, p + bs))
    p += bs

for t in targets:
    hit = None
    for bi, (s, e) in enumerate(bodies):
        if s <= t < e:
            hit = (bi, s, e)
            break
    if hit is None:
        print(f"0x{t:x}: NOT IN ANY BODY")
        continue
    bi, s, e = hit
    print(f"0x{t:x}: body {bi} (func {bi + 0 if False else bi}, 0x{s:x}..0x{e:x}, {e - s} B)")
    w = 48
    lo = max(s, t - w)
    hi = min(e, t + w)
    print("  context: " + data[lo:hi].hex(" "))
