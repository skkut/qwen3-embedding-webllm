#!/usr/bin/env python3
"""Print every top-level section: id, offset, size — debug why the scan mis-syncs."""
b = open("/home/ksara/NAME-dump.wasm", "rb").read()
print("file size:", len(b))
print("header:", b[:8].hex())
i = 8
n = 0
while i < len(b) and n < 40:
    sid = b[i]
    i += 1
    size = 0
    s = 0
    while True:
        x = b[i]
        i += 1
        size |= (x & 0x7F) << s
        if not (x & 0x80):
            break
        s += 7
    print(f"section id={sid} at offset {i - 2}, size={size}, content starts: {b[i:i+12].hex()}")
    i += size
    n += 1
print("scan ended at:", i, "of", len(b))
