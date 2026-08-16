#!/usr/bin/env python3
"""Map data segment coverage and decode strings at given pool addresses.

Usage: pool-coverage.py <wat> <addr> [addr...]
"""
import re
import sys

wat_path = sys.argv[1]
addrs = [int(a) for a in sys.argv[2:]]
wat = open(wat_path, encoding="utf-8").read()

# find data segments: (data $N (i32.const BASE) "..." "..." ...) possibly multiline
dsegs = []
for m in re.finditer(r"\(data \$\d+ \(i32\.const (\d+)\)((?: \"(?:[^\"\\]|\\.)*\")*)", wat):
    base = int(m.group(1))
    body = m.group(2)
    slen = 0
    for sm in re.finditer(r'"((?:[^"\\]|\\.)*)"', body):
        s = sm.group(1)
        out = []
        i = 0
        while i < len(s):
            if s[i] == "\\":
                if i + 1 < len(s) and s[i + 1] in "\\\"":
                    out.append(s[i + 1])
                    i += 2
                elif i + 2 < len(s) and re.match(r"[0-9a-fA-F]{2}", s[i + 1 : i + 3]):
                    out.append(chr(int(s[i + 1 : i + 3], 16)))
                    i += 3
                else:
                    i += 2
            else:
                out.append(s[i])
                i += 1
        slen += len(out)
    dsegs.append((base, slen, body))

dsegs.sort()
print(f"data segments: {len(dsegs)}")
for b, sl, _ in dsegs:
    print(f"  base {b} len {sl} end {b + sl}")

# per-address decode
for a in addrs:
    for b, sl, body in dsegs:
        if b <= a < b + sl:
            off = a - b
            # rebuild full segment bytes
            full = bytearray()
            for sm in re.finditer(r'"((?:[^"\\]|\\.)*)"', body):
                s = sm.group(1)
                i = 0
                while i < len(s):
                    if s[i] == "\\":
                        if i + 1 < len(s) and s[i + 1] in "\\\"":
                            full.append(ord(s[i + 1]))
                            i += 2
                        elif i + 2 < len(s) and re.match(r"[0-9a-fA-F]{2}", s[i + 1 : i + 3]):
                            full.append(int(s[i + 1 : i + 3], 16))
                            i += 3
                        else:
                            i += 2
                    else:
                        full.extend(s[i].encode("utf-8"))
                        i += 1
            nxt = full[off : off + 120]
            nxt = nxt.split(b"\x00")[0]
            try:
                s = nxt.decode("utf-8")
            except UnicodeDecodeError:
                s = nxt.decode("latin1")
            print(f"addr {a}: off {off} (seg base {b}): str={s!r}")
            break
    else:
        print(f"addr {a}: NOT in any data segment")
