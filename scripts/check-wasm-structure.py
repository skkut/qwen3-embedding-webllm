#!/usr/bin/env python3
"""Check the structural invariants of a (possibly patched) model wasm:

1. Import list (index -> module/name)  ->  is index 5 still fd_write?
2. Type of func 1819 (the shape_func2 invoker) vs type 6 used by the guard's
   call_indirect  ->  does table[2344]'s element match the call signature?
3. Elem section: count + each segment's offset expr (elem-offset patch check)
4. Whether the elem-offset patch (`41 01 0b` -> `41 00 0b`) is present.

Usage: check-wasm-structure.py <in.wasm>
"""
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


pos = 8
types = []
imports = []
fn_types = None  # (payload, funcidx->typeidx list)
elem_sec = None
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, size_end = uleb(data, pos)
    payload = size_end
    if sid == 1:  # type
        tc, p = uleb(data, payload)
        for ti in range(tc):
            assert data[p] == 0x60
            p += 1
            np, p = uleb(data, p)
            params = list(data[p : p + np])
            p += np
            nr, p = uleb(data, p)
            results = list(data[p : p + nr])
            p += nr
            types.append((params, results))
    elif sid == 2:  # import
        cnt, p = uleb(data, payload)
        for _ in range(cnt):
            mlen, p = uleb(data, p)
            mod = data[p : p + mlen].decode()
            p += mlen
            nlen, p = uleb(data, p)
            name = data[p : p + nlen].decode()
            p += nlen
            kind = data[p]
            p += 1
            if kind == 0:
                tidx, p = uleb(data, p)
                imports.append((mod, name, "func", tidx))
            elif kind == 1:
                t = data[p]
                p += 1
                imports.append((mod, name, "table", t))
            elif kind == 2:
                t = data[p]
                p += 1
                imports.append((mod, name, "memory", t))
            elif kind == 3:
                t = data[p]
                p += 1
                imports.append((mod, name, "global", t))
            else:
                imports.append((mod, name, f"kind{kind}", None))
    elif sid == 3:  # function
        cnt, p = uleb(data, payload)
        fn_types = []
        for _ in range(cnt):
            t, p = uleb(data, p)
            fn_types.append(t)
    elif sid == 9:  # element
        cnt, p = uleb(data, payload)
        elem_sec = []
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
                elem_sec.append((off, inds, data[payload : p]))
            else:
                elem_sec.append((None, None, None))
    pos = payload + size

print("=== imports ===")
for i, (mod, name, kind, extra) in enumerate(imports):
    mark = "  <-- index 5" if i == 5 else ""
    print(f"  [{i}] {mod}.{name} ({kind}){mark}")

if fn_types:
    n = len(imports)
    t1819 = fn_types[1819 - n]
    print(f"\n=== func 1819 (table[2344]) === typeidx {t1819} = {types[t1819]}")
    t6 = fn_types[1288 - n] if 1288 >= n else None
    # the guard (body 1288 / func 1299) itself; its call_indirect type is
    # in the body, but the callee's type must match what the guard uses:
    # type 6 per the guard-dump patch. Print type 6:
    print(f"=== type 6 = {types[6]} (guard's call_indirect signature) ===")
    print(f"match: {types[t1819] == types[6]}")

print(f"\n=== elem section: {len(elem_sec)} segments ===")
for i, (off, inds, raw) in enumerate(elem_sec):
    if off is None:
        print(f"  seg{i}: (non-active)")
        continue
    span = ""
    if inds:
        lo = min(inds)
        hi = max(inds)
        span = f" (funcs {lo}..{hi}, {len(inds)} entries)"
    print(f"  seg{i}: offset={off}{span}")
    # check the raw offset expr bytes for the elem-offset patch signature
    off_expr = raw[: raw.find(b"\x0b") + 1]
    if off_expr == b"\x41\x00\x0b":
        print(f"    !!! seg{i} offset expr = 41 00 0b  (elem-offset PATCH PRESENT)")
    elif off_expr == b"\x41\x01\x0b":
        print(f"    seg{i} offset expr = 41 01 0b  (pristine)")
    else:
        print(f"    seg{i} offset expr = {off_expr.hex(' ')}")

# quick check for the elem-offset signature anywhere in the elem section
import re

raw_all = open(path, "rb").read()
print(f"\n'41 01 0b' occurrences: {raw_all.count(bytes.fromhex('41010b'))}")
print(f"'41 00 0b' occurrences: {raw_all.count(bytes.fromhex('41000b'))}")
