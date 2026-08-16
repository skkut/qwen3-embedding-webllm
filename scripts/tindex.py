#!/usr/bin/env python3
"""Print the function at a given table index (or list a range).
Usage: tindex.py <in.wasm> <table_idx>..."""
import sys

path = sys.argv[1]
targets = [int(x) for x in sys.argv[2:]]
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
        p = pos
        cnt, p = uleb(data, p)
        for i in range(cnt):
            flags, p = uleb(data, p)
            if flags == 0:
                assert data[p] == 0x41
                p += 1
                off, p = uleb(data, p)
                assert data[p] == 0x0B
                p += 1
                nc, p = uleb(data, p)
                inds = []
                for _ in range(nc):
                    fi, p = uleb(data, p)
                    inds.append(fi)
                for t in targets:
                    if off <= t < off + nc:
                        print(f"table[{t}] = func {inds[t - off]} "
                              f"(body {inds[t - off] - 11})")
                    else:
                        print(f"table[{t}] = UNINITIALIZED (outside segment)")
        break
    pos += size
