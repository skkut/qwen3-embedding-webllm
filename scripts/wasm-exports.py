#!/usr/bin/env python3
"""List a wasm module's exports (func indices) and any custom name-section
entries for functions — used to locate the compiled `prefill` entry and map
the graph nodes it dispatches.

Usage: wasm-exports.py <in.wasm>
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
import_count = 0
fn_count = None
names = {}  # func index -> name (from the name section)

while pos < len(data):
    sid = data[pos]
    sec_start = pos
    pos += 1
    size, size_end = uleb(data, pos)
    payload = size_end
    if sid == 0:
        # custom section: name section is sub-id 1 (function names)
        sub, p = uleb(data, payload)
        if sub == 1:
            cnt, p = uleb(data, p)
            for _ in range(cnt):
                idx, p = uleb(data, p)
                ln, p = uleb(data, p)
                names[idx] = data[p : p + ln].decode("utf-8", "replace")
                p += ln
    elif sid == 2:
        cnt, p = uleb(data, payload)
        for _ in range(cnt):
            ln, p = uleb(data, p)
            p += ln
            ln, p = uleb(data, p)
            p += ln
            kind = data[p]
            p += 1
            if kind == 0:
                import_count += 1
                _, p = uleb(data, p)
            elif kind == 1:
                p += 2
                flags = data[p]
                p += 1
                p += 8 if flags & 0x08 else 4
            elif kind == 2:
                flags = data[p]
                p += 1
                p += 8 if flags & 0x08 else 4
            elif kind == 3:
                p += 2
            else:
                raise SystemExit(f"bad import kind {kind}")
    elif sid == 3:
        fn_count, _ = uleb(data, payload)
    elif sid == 7:
        cnt, p = uleb(data, payload)
        print(f"exports ({cnt}):")
        for _ in range(cnt):
            ln, p = uleb(data, p)
            name = data[p : p + ln].decode("utf-8", "replace")
            p += ln
            kind = data[p]
            p += 1
            idx, p = uleb(data, p)
            if kind == 0:  # func
                print(f"  func[{idx}]  {name}")
            else:
                print(f"  kind={kind} idx={idx}  {name}")
    pos = payload + size

print(f"\nimports: {import_count}, functions: {fn_count}")
print(f"name-section entries: {len(names)}")
if names:
    for idx, name in list(names.items())[:30]:
        print(f"  func {idx}: {name}")
