#!/usr/bin/env python3
"""Decode NUL-delimited strings at given linear-memory addresses from a wasm-dis dump.

Handles ALL data segments (wasm-dis emits thousands of small ones, plus the
giant pool at 1024). For each address, finds the containing segment (last
segment with base <= addr), decodes its escaped payload, and prints the
NUL-delimited string containing the offset.

Usage: wat-strings.py <wat> <addr> [addr...]
"""
import re
import sys

wat_path = sys.argv[1]
addrs = [int(a) for a in sys.argv[2:]]

# Collect segments: (base, raw_escaped_payload) preserving order.
# Segment lines look like:  (data $N (i32.const BASE) "escaped..."
segments = []
pat = re.compile(r'^\s*\(data \$(\d+) \(i32\.const (\d+)\) "((?:[^"\\]|\\.)*)"', re.M)
for m in pat.finditer(open(wat_path, encoding="utf-8", errors="replace").read()):
    base = int(m.group(2))
    esc = m.group(3)
    blob = bytearray()
    i = 0
    while i < len(esc):
        c = esc[i]
        if c == "\\":
            i += 1
            c2 = esc[i]
            if c2 in "0123456789abcdefABCDEF":
                blob.append(int(esc[i : i + 2], 16))
                i += 2
            elif c2 == "n":
                blob.append(0x0A)
                i += 1
            elif c2 == "r":
                blob.append(0x0D)
                i += 1
            elif c2 == "t":
                blob.append(0x09)
                i += 1
            elif c2 == '"':
                blob.append(0x22)
                i += 1
            elif c2 == "\\":
                blob.append(0x5C)
                i += 1
            else:
                blob.append(ord(c2))
                i += 1
        else:
            blob.append(ord(c))
            i += 1
    segments.append((base, bytes(blob)))

print(f"parsed {len(segments)} segments")
for a in addrs:
    # find the last segment with base <= a (segments are emitted in order)
    base, blob = None, None
    for b, bl in segments:
        if b <= a:
            base, blob = b, bl
        else:
            break
    if base is None or a >= base + len(blob):
        print(f"\naddr {a}: NOT COVERED (last base {base})")
        continue
    off = a - base
    s, e = off, off
    while s > 0 and blob[s - 1] != 0:
        s -= 1
    while e < len(blob) and blob[e] != 0:
        e += 1
    print(
        f"\naddr {a} (seg base {base}, off {off}): "
        f"[{bytes(blob[s:e]).decode('utf-8', errors='replace')}]"
    )
    nxt = e + 1
    e2 = nxt
    while e2 < len(blob) and blob[e2] != 0:
        e2 += 1
    if e2 < len(blob) and e2 - nxt > 0:
        print(f"  next: [{bytes(blob[nxt:e2]).decode('utf-8', errors='replace')}]")
