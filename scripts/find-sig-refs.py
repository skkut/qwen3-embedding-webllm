#!/usr/bin/env python3
"""Find wasm functions that reference a data-section string offset.

Scan every function body for the LEB128 encoding of `i32.const <offset>`
followed by a `call` — i.e. functions that use a string constant as an
error-message argument. Usage: find-sig-refs.py <wasm> <offset> [more...]
"""
import sys

data = open(sys.argv[1], "rb").read()
targets = [int(a) for a in sys.argv[2:]]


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


def uleb_enc(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


# section walk to code payload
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

bodies = []  # (start, end)
for bi in range(cnt):
    bs, p = uleb(data, p)
    bodies.append((p, p + bs))
    p += bs

for t in targets:
    pat = b"\x41" + uleb_enc(t)  # i32.const <t>
    hits = []
    for bi, (s, e) in enumerate(bodies):
        body = bytes(data[s:e])
        idx = 0
        while True:
            idx = body.find(pat, idx)
            if idx < 0:
                break
            hits.append((bi, idx))
            idx += 1
    print(f"offset {t} (0x{t:x}): {len(hits)} refs in function bodies:")
    for bi, idx in hits:
        print(f"  body {bi} at body-rel 0x{idx:x}")
