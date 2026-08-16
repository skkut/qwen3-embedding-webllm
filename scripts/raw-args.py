#!/usr/bin/env python3
"""Print the raw 96-byte args buffer + per-entry pads from a desc-dump smoke log.

The decoder in decode-descdump.py only prints F@16t and S@16t+8, skipping the
padding slots (16t+4, 16t+12). This prints everything.
"""
import re
import json
import sys

log = open(sys.argv[1], encoding="utf-8", errors="replace").read()
seen = set()
for line in log.split("\n"):
    if "[FDWRITE fd=2]" not in line:
        continue
    m = re.search(r'\[FDWRITE fd=2\] "((?:[^"\\]|\\.)*)"', line)
    if not m:
        continue
    try:
        raw = json.loads('"' + m.group(1) + '"').encode("latin1")
    except Exception:
        continue
    if len(raw) < 288:
        continue
    d = raw[:288]
    if d.hex() in seen:
        continue
    seen.add(d.hex())
    print("ARGS[0..95]:", d[0:96].hex(" "))
    print()
    for t in range(5):
        base = 16 * t
        f = int.from_bytes(d[base : base + 4], "little")
        p = int.from_bytes(d[base + 4 : base + 8], "little")
        s = int.from_bytes(d[base + 8 : base + 12], "little")
        q = int.from_bytes(d[base + 12 : base + 16], "little")
        print(f"t{t}: [0x{base:02x}]=0x{f:08x}  [0x{base+4:02x}]=0x{p:08x}  "
              f"[0x{base+8:02x}]=0x{s:08x}  [0x{base+12:02x}]=0x{q:08x}")
    break
