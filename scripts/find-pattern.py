#!/usr/bin/env python3
"""Find all occurrences of a byte pattern in a wasm and map them to bodies."""
import sys

data = open(sys.argv[1], "rb").read()
pat = bytes.fromhex(sys.argv[2])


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

i = 0
while True:
    i = data.find(pat, i)
    if i < 0:
        break
    body = "?"
    for bi, (s, e) in enumerate(bodies):
        if s <= i < e:
            body = f"body {bi} (rel 0x{i - s:x})"
            break
    print(f"file 0x{i:x}  {body}  ctx: " + data[i - 12 : i + 20].hex(" "))
    i += 1
