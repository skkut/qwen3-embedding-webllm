#!/usr/bin/env python3
"""Resolve table indices to function indices via the element section.

Usage: elem-lookup.py <in.wasm> <table-index> [more...]
"""
import sys

data = open(sys.argv[1], "rb").read()
targets = [int(a) for a in sys.argv[2:]]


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


# element section = id 9
pos = 8
segments = []
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, size_end = uleb(data, pos)
    if sid == 9:
        p = size_end
        cnt, p = uleb(data, p)
        for _ in range(cnt):
            flags, p = uleb(data, p)
            kind = flags & 0x7
            if kind == 0:  # active, table 0, expr offset
                off = []
                while data[p] != 0x0B:
                    off.append(data[p])
                    p += 1
                p += 1  # end
                # NOTE: flags=0 (MVP encoding) has NO elemkind byte;
                # the count follows the offset expr directly.
                nc, p = uleb(data, p)
                funcs = []
                for _ in range(nc):
                    fi, p = uleb(data, p)
                    funcs.append(fi)
                segments.append((0, off, funcs))
            elif kind == 1:  # passive, expr
                p += 1  # elemkind 0x00
                nc, p = uleb(data, p)
                funcs = []
                for _ in range(nc):
                    fi, p = uleb(data, p)
                    funcs.append(fi)
                segments.append((None, None, funcs))
            elif kind == 2:  # active, tableidx + expr
                ti, p = uleb(data, p)
                off = []
                while data[p] != 0x0B:
                    off.append(data[p])
                    p += 1
                p += 1
                p += 1
                nc, p = uleb(data, p)
                funcs = []
                for _ in range(nc):
                    fi, p = uleb(data, p)
                    funcs.append(fi)
                segments.append((ti, off, funcs))
            else:
                print(f"unsupported elem kind {kind}")
                break
        break
    pos = size_end + size

print(f"{len(segments)} element segments")
# build the flat table mapping (offset + funcs)
table = {}  # table index -> func index
for ti, off, funcs in segments:
    base = None
    if off is not None and off and off[0] == 0x41:  # i32.const
        base = off[1] if len(off) > 2 else off[1]
    if base is None:
        base = 0
    for i, f in enumerate(funcs):
        table[base + i] = f

for t in targets:
    print(f"table[{t}] -> func {table.get(t, '?')}")
