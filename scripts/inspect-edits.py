#!/usr/bin/env python3
"""Inspect the two edited regions of a shape2dump-v2-patched wasm:
body 1808's splice and the appended dump body at the code section end.
Usage: inspect-edits.py <in.wasm>
"""
import sys

data = open(sys.argv[1], "rb").read()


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


pos = 8
code_payload = code_size = None
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, size_end = uleb(data, pos)
    if sid == 10:
        code_payload, code_size = size_end, size
        break
    pos = size_end + size

# walk bodies
p = code_payload
cnt, p = uleb(data, p)
sizes = []
for bi in range(cnt):
    bs, p = uleb(data, p)
    sizes.append((bi, p, bs))
    p += bs

# body 1808 splice
bi, p, bs = sizes[1808]
print(f"body 1808: size LEB {bs}, code starts 0x{p:x}")
print(f"  first 8 bytes: {data[p:p+8].hex(' ')}")
print(f"  expect: 20 01 10 89 13 ... (local.get 1 / call 2441)")

# the appended body = last body
bi, p, bs = sizes[-1]
print(f"\nlast body (idx {bi}): size {bs}, starts 0x{p:x}")
print(f"  first 12 bytes: {data[p:p+12].hex(' ')}")
print(f"  expect: 01 03 7f 23 00 41 a0 01 6b 22 04 24 00 (dump prologue)")

# sum the bodies + count LEB and compare with declared
real = 2 + sum(2 + b for _, _, b in sizes)  # count LEB(2) + each body LEB + body
print(f"\ncode section: declared {code_size}, walked real {real}, delta {real - code_size}")

# find the file offset where the last body ends
last_off = sizes[-1][1] + sizes[-1][2]
print(f"code section content ends at 0x{last_off:x}; declared end 0x{code_payload + code_size:x}")
print(f"bytes after content: {len(data) - last_off} (file tail)")
