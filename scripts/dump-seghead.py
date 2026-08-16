#!/usr/bin/env python3
"""Dump the raw start of the data section content to see the segment encoding."""
b = open("/home/ksara/base-orig.wasm", "rb").read()
i = 8
while i < len(b):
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
    if sid == 11:
        print(f"data section at {i}, size {size}")
        print("first 128 bytes hex:", b[i:i+128].hex())
        print("ascii:", b[i:i+128].decode("latin1", errors="replace"))
        break
