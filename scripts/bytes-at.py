#!/usr/bin/env python3
"""Print raw bytes at a file offset from a wasm. Usage: bytes-at.py <file> <off-hex> [n]"""
import sys

data = open(sys.argv[1], "rb").read()
off = int(sys.argv[2], 16) if sys.argv[2].lower().startswith("0x") else int(sys.argv[2])
n = int(sys.argv[3]) if len(sys.argv) > 3 else 16
print(f"bytes at 0x{off:x} (body-rel 0x{off - 0x286bdb:x} of body 1683):")
print(data[off : off + n].hex(" "))
