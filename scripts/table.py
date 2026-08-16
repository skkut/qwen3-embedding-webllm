#!/usr/bin/env python3
"""Read the table + element sections: map table indices to function indices.
Usage: table.py <in.wasm>"""
import sys

path = sys.argv[1]
data = open(path, "rb").read()
assert data[:4] == b"\x00asm"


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


def sleb(d, p):
    v = 0
    sh = 0
    while True:
        b = d[p]
        p += 1
        v |= (b & 0x7F) << sh
        sh += 7
        if not (b & 0x80):
            if sh < 32 and (b & 0x40):
                v |= -(1 << sh)
            return v, p


pos = 8
tab = None
elem = None
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, pos = uleb(data, pos)
    if sid == 4:  # table
        cnt, p = uleb(data, pos)
        for _ in range(cnt):
            et = data[p]
            p += 1
            f = data[p]
            p += 1
            p += 4
            if f & 1:
                p += 4
        tab = (cnt, p)
    elif sid == 9:  # element
        cnt, p = uleb(data, pos)
        print(f"element segments: {cnt}")
        for i in range(cnt):
            flags, p = uleb(data, p)
            if flags & 1:
                # passive (no offset expr); may have elemkind + funcidx vec
                if flags & 3 == 1:
                    ek = data[p]; p += 1  # elemkind
                    nc, p = uleb(data, p)
                    inds = []
                    for _ in range(nc):
                        fi, p = uleb(data, p)
                        inds.append(fi)
                    print(f"  seg{i}: passive funcs: {inds}")
                elif flags & 7 == 5:
                    # declarative, funcref, vec of expr
                    nc, p = uleb(data, p)
                    for _ in range(nc):
                        e = data[p]; p += 1
                        if e == 0xd2:
                            _, p = uleb(data, p)
                        elif e == 0xd0:
                            p += 1
                        else:
                            print(f"    weird expr op {e:#x}")
                else:
                    print(f"  seg{i}: passive flags={flags} (unparsed)")
            else:
                # active: tableidx + offset expr + funcidx vec
                ti, p = uleb(data, p)
                e = data[p]; p += 1
                off = None
                offb = []
                while e != 0x0b:
                    offb.append(e)
                    if e == 0x41:
                        v, p = uleb(data, p)
                        off = v
                        offb.append(v)
                    elif e == 0x23:
                        v, p = uleb(data, p)
                        offb.append(v)
                    else:
                        offb.append("?")
                    e = data[p]; p += 1
                nc, p = uleb(data, p)
                inds = []
                for _ in range(nc):
                    fi, p = uleb(data, p)
                    inds.append(fi)
                print(f"  seg{i}: active table={ti} offset_expr={offb} funcs={len(inds)}: "
                      f"{inds[:16]}{'...' if len(inds) > 16 else ''}")
                for fi in (0, 14, 24, 213, 1299, 1300, 2441):
                    try:
                        j = inds.index(fi)
                    except ValueError:
                        print(f"    func {fi}: not in element segment")
                        continue
                    print(f"    func {fi} at table position {j}")
        elem = p
    pos += size

print(f"\ntable section: {tab}")
# resolve specific indices
if elem is not None:
    pass  # already printed
