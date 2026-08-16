#!/usr/bin/env python3
"""Hexdump the element section header and parse it correctly."""
import sys

path = sys.argv[1]
data = open(path, "rb").read()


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
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, pos = uleb(data, pos)
    if sid == 9:
        print(f"element section: size {size}, bytes:")
        print(data[pos : pos + min(size, 96)].hex(" "))
        # parse
        p = pos
        cnt, p = uleb(data, p)
        print(f"count={cnt}")
        for i in range(cnt):
            flags, p = uleb(data, p)
            print(f"seg{i}: flags={flags}")
            if flags == 0:  # active, table 0, offset expr, funcidx vec
                e = data[p]
                p += 1
                off = None
                if e == 0x41:
                    off, p = uleb(data, p)
                    print(f"  offset = {off}")
                e2 = data[p]
                p += 1
                print(f"  expr end byte: 0x{e2:02x}")
                nc, p = uleb(data, p)
                print(f"  funcidx count = {nc}")
                inds = []
                for _ in range(nc):
                    fi, p = uleb(data, p)
                    inds.append(fi)
                # reverse map
                for fi in (14, 1299, 0):
                    if fi in inds:
                        print(f"  func {fi} -> table[{off + inds.index(fi)}]")
                    else:
                        print(f"  func {fi} not in this segment")
                # what's at table 213 and table 0?
                for ti2 in (0, 213, 1480):
                    if off <= ti2 < off + nc:
                        print(f"  table[{ti2}] = func {inds[ti2 - off]}")
                    else:
                        print(f"  table[{ti2}] = UNINITIALIZED (outside segment)")
                print(f"  funcs[0..5] = {inds[:6]}, last = {inds[-3:]}")
        break
    pos += size
