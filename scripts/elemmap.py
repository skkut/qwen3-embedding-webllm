#!/usr/bin/env python3
"""Map elem segment entries -> func indices, and identify funcs 1480-1483, 2290-2292."""
import sys

data = open("/home/ksara/qwen-regidx.wasm", "rb").read()
pos = 8
sections = {}
while pos < len(data):
    sid = data[pos]
    size = 0
    shft = 0
    pos += 1
    while True:
        b = data[pos]
        pos += 1
        size |= (b & 0x7F) << shft
        shft += 7
        if not (b & 0x80):
            break
    sections.setdefault(sid, []).append((pos, size))
    pos += size


def leb(b, i):
    v = 0
    sh = 0
    while True:
        c = b[i]
        i += 1
        v |= (c & 0x7F) << sh
        sh += 7
        if not (c & 0x80):
            break
    return v, i


# elem section id 9: segments of {offset-expr, vec of func idx}
elem = []
for start, size in sections.get(9, []):
    p = start
    n, p = leb(data, p)
    for _ in range(n):
        flags, p = leb(data, p)
        if flags == 0:  # active, offset expr + vec(funcidx)
            assert data[p] == 0x41
            off, p = leb(data, p + 1)
            assert data[p] == 0x0B
            p += 1
            cnt, p = leb(data, p)
            idxs = []
            for _ in range(cnt):
                fi, p = leb(data, p)
                idxs.append(fi)
            elem.append((off, idxs))
        elif flags == 1:  # passive, elemkind + vec
            ek, p = leb(data, p)
            cnt, p = leb(data, p)
            idxs = []
            for _ in range(cnt):
                fi, p = leb(data, p)
                idxs.append(fi)
            elem.append((None, idxs))
        else:
            print(f"elem flags {flags} unsupported")
            break

for off, idxs in elem:
    print(f"elem seg offset={off} count={len(idxs)}")

# function section id 3: type indices
fstart, fsize = sections.get(3, [])[0]
p = fstart
nf, p = leb(data, p)
ftypes = []
for _ in range(nf):
    ti, p = leb(data, p)
    ftypes.append(ti)
print(f"{nf} functions")

# type section id 1
tstart, tsize = sections.get(1, [])[0]
p = tstart
nt, p = leb(data, p)
types = []
for _ in range(nt):
    form, p = leb(data, p)
    assert form == 0x60
    np_, p = leb(data, p)
    params = []
    for _ in range(np_):
        t, p = leb(data, p)
        params.append(t)
    nr, p = leb(data, p)
    res = []
    for _ in range(nr):
        t, p = leb(data, p)
        res.append(t)
    types.append((params, res))

for fi in [int(a) for a in sys.argv[1:]]:
    t = ftypes[fi]
    print(f"func {fi}: type {t} {types[t]}")


def typestr(t):
    names = {0x7F: "i32", 0x7E: "i64", 0x7D: "f32", 0x7C: "f64"}
    p, r = types[t]
    return "(" + " ".join(names.get(x, hex(x)) for x in p) + ")->" + " ".join(names.get(x, hex(x)) for x in r)


# show funcs at elem positions 2270-2360 (the kernel block)
for off, idxs in elem:
    if off == 1:
        print("\nelem positions around kernels:")
        for i in range(2270, min(2362, len(idxs))):
            fi = idxs[i]
            print(f"  elem[{i}] -> func {fi} (type {ftypes[fi]})")
        break
