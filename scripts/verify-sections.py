#!/usr/bin/env python3
"""Verify every section's declared size vs actual decoded size.

Usage: verify-sections.py <in.wasm>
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


names = {1: "type", 2: "import", 3: "function", 4: "table", 5: "memory",
         6: "global", 7: "export", 8: "start", 9: "element", 10: "code",
         11: "data", 12: "datacount", 13: "tag"}
pos = 8
while pos < len(data):
    sid = data[pos]
    sec_start = pos
    pos += 1
    size, size_end = uleb(data, pos)
    payload_end = size_end + size
    name = names.get(sid, f"sec{sid}")
    if payload_end > len(data):
        print(f"  {name} @0x{sec_start:x}: declared {size}, but file only has "
              f"{len(data) - size_end} bytes after header -> SHORT BY "
              f"{payload_end - len(data)}")
        break
    if sid == 10:  # code: walk bodies, sum
        p = size_end
        cnt, p = uleb(data, p)
        total = 0
        for i in range(cnt):
            bs, p = uleb(data, p)
            total += p + bs
            p += bs
            # track p relative to section start
            if i == cnt - 1:
                real = p - size_end
                print(f"  code @0x{sec_start:x}: declared {size}, actual {real}, "
                      f"delta {real - size}, bodies {cnt}")
    pos = payload_end
print(f"total file: {len(data)} bytes")
