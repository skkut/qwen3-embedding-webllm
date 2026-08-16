#!/usr/bin/env python3
"""Patch the qwen model wasm: elem segment offset 1 -> 0.

The registrations pair each kernel name with its ELEM POSITION as faddr, but
the elem segment declares table offset 1, so call_indirect table[faddr] lands
on the previous kernel. Changing the offset to 0 aligns every dispatch.
"""
import sys

def read_leb(b, i):
    r = 0
    s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        if not (x & 0x80):
            return r, i
        s += 7

WASM = sys.argv[1]
OUT = sys.argv[2]

b = bytearray(open(WASM, "rb").read())
i = 8
elem_off = None
elem_size = None
while i < len(b):
    sid = b[i]
    i += 1
    size, i = read_leb(b, i)
    if sid == 9:
        elem_off = i
        elem_size = size
        break
    i += size

assert elem_off is not None, "elem section not found"
content = bytes(b[elem_off:elem_off + elem_size])
print(f"elem section at {elem_off}, size {elem_size}")
print(f"head: {content[:24].hex()}")

# parse segments: flags byte
j = 0
segs = 0
while j < len(content):
    flags = content[j]
    j += 1
    if flags == 0x00:
        # active, table 0: offset expr then vec(funcidx)
        assert content[j] == 0x41, f"expected i32.const at {j}, got {content[j]:#x}"
        j += 1
        off, j = read_leb(content, j)
        assert content[j] == 0x0B
        j += 1
        n, j = read_leb(content, j)
        j += n  # skip func indices (1 byte each if small)
        print(f"  seg {segs}: flags=0x00 active, offset={off}, count={n}")
        segs += 1
    elif flags == 0x01:
        # passive: vec(funcidx)
        n, j = read_leb(content, j)
        j += n
        print(f"  seg {segs}: flags=0x01 passive, count={n}")
        segs += 1
    else:
        print(f"  unknown elem flags {flags:#x} at {j - 1}")
        break
print(f"total elem segments: {segs}")

# patch all "i32.const 1, end" offset exprs in the elem section to const 0
# (find the exact byte: 41 01 0b)
patched = 0
data = b[elem_off:elem_off + elem_size]
for k in range(len(data) - 2):
    if data[k] == 0x41 and data[k + 1] == 0x01 and data[k + 2] == 0x0B:
        b[elem_off + k + 1] = 0x00
        patched += 1
print(f"patched offset constants: {patched}")
print(f"head after: {bytes(b[elem_off:elem_off + 24]).hex()}")

open(OUT, "wb").write(b)
print(f"wrote {OUT} ({len(b)} bytes)")
