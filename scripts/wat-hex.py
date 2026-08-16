#!/usr/bin/env python3
"""Hexdump the R2c pool at given addresses (decode .wat data segment)."""
import re
import sys

wat = open("/home/ksara/r2c.wat", encoding="utf-8").read()


def unescape(s):
    out = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            n = s[i + 1]
            if n == "x" or (n in "0123456789abcdefABCDEF"):
                out.append(int(s[i + 1 : i + 3], 16))
                i += 3
            elif n == "n":
                out.append(0x0A)
                i += 2
            elif n == "t":
                out.append(0x09)
                i += 2
            elif n == "r":
                out.append(0x0D)
                i += 2
            elif n == '"':
                out.append(0x22)
                i += 2
            elif n == "'":
                out.append(0x27)
                i += 2
            elif n == "\\":
                out.append(0x5C)
                i += 2
            elif n == "u":
                out.extend(chr(int(s[i + 2 : i + 6], 16)).encode("utf-8"))
                i += 6
            else:
                print("unknown esc", n)
                sys.exit(1)
        else:
            out.extend(c.encode("utf-8"))
            i += 1
    return bytes(out)


segs = []
for m in re.finditer(r"\(data[^)]*?\(i32\.const (\d+)\)\s*\"((?:[^\"\\]|\\.)*)\"", wat):
    segs.append((int(m.group(1)), unescape(m.group(2))))
segs.sort()

for addr_s in sys.argv[1:]:
    addr = int(addr_s)
    for base, payload in segs:
        if base <= addr < base + len(payload):
            off = addr - base
            chunk = payload[off : off + 96]
            # printable span: show up to the first NUL or 96 bytes
            ascii_ = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            print(f"addr {addr} (seg {base}, off {off}):")
            print(f"  hex: {' '.join(f'{b:02x}' for b in chunk)}")
            print(f"  txt: {ascii_}")
            # find NUL-terminated string start at addr
            nz = 0
            while off + nz < len(payload) and payload[off + nz] != 0:
                nz += 1
            s = payload[off : off + nz]
            if s:
                print(f"  str: {s.decode('utf-8', 'replace')!r}")
            break
    else:
        print(f"addr {addr}: outside all segments")
