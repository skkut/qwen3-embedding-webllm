#!/usr/bin/env python3
"""Map V8 stack-trace offsets (wasm-function[N]:0xOFF) to function bodies.

V8's 0xOFF in wasm error stack traces is relative to SOME base inside the
module (code section id byte / size field / payload / first body). This script
enumerates all function bodies correctly (proper import parsing — the earlier
wasm-offset-map.py misparsed non-function import entries, yielding a bogus
import count) and reports, for each stack frame, which body the offset lands
in under four candidate bases. The correct base is the one that makes
(containing body index) == (N - import_count) AND the intra-body delta
plausible for every frame simultaneously.

Usage: stackmap.py <module.wasm> [stack offsets in hex...]
"""
import sys

MOD = sys.argv[1]
offs = [int(x, 16) for x in sys.argv[2:]] if len(sys.argv) > 2 else []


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


data = open(MOD, "rb").read()
assert data[:4] == b"\x00asm"

# --- section walk, parse import section properly ---
pos = 8
import_count = 0
code_off = None
code_sec_id = None
while pos < len(data):
    sid = data[pos]
    sec_id_pos = pos
    pos += 1
    size, pos = uleb(data, pos)
    size_leb_len = pos - (sec_id_pos + 1)
    if sid == 2:
        cnt, p = uleb(data, pos)
        for _ in range(cnt):
            ln, p = uleb(data, p)
            p += ln
            ln, p = uleb(data, p)
            p += ln
            kind = data[p]
            p += 1
            if kind == 0:          # func import: typeidx
                import_count += 1
                _, p = uleb(data, p)
            elif kind == 1:        # table: reftype + limits
                p += 1
                flags = data[p]
                p += 1
                p += 8 if flags & 0x08 else 4
            elif kind == 2:        # memory: limits
                flags = data[p]
                p += 1
                p += 8 if flags & 0x08 else 4
            elif kind == 3:        # global: valtype + mut
                p += 2
            else:
                raise SystemExit(f"bad import kind {kind}")
        print(f"import section: {cnt} entries, {import_count} FUNC imports")
    elif sid == 10:
        code_off = pos            # payload start (after size leb, before count)
        code_sec_id = sec_id_pos  # the 0x0A byte
        code_size_leb_len = size_leb_len
        break
    pos += size

assert code_off is not None
cnt, p = uleb(data, code_off)
count_leb_len = p - code_off
first_body_off = p
bodies = []  # (start_file, size)
for _ in range(cnt):
    body_size, p = uleb(data, p)
    bodies.append((p, body_size))
    p += body_size
print(f"code section: id@0x{code_sec_id:x} size_leb={code_size_leb_len}B "
      f"count={cnt} ({count_leb_len}B) payload@0x{code_off:x} "
      f"first_body@0x{first_body_off:x} ({len(bodies)} bodies)")

# candidate bases: file offset of section-relative 0
bases = {
    "at section id byte": code_sec_id,
    "at section size field": code_sec_id + 1,
    "at payload (before count)": code_off,
    "at first body": first_body_off,
}
# precompute bodies in section-relative coords for each base
rel = {name: [(s - b, sz) for s, sz in bodies] for name, b in bases.items()}

frames = []  # (N, 0xOFF) from argv
for i in range(0, len(offs), 2):
    n = offs[i]
    o = offs[i + 1]
    frames.append((n, o))
if not frames:
    frames = [
        (1856, 0x2B86DB), (1859, 0x2B8756), (1299, 0x218A6C),
        (885, 0x1E8637), (893, 0x1ED335), (888, 0x1EA506),
        (885, 0x1E892D), (895, 0x1EE070), (25, 0x07E110),
    ]

print("\nfunction index N (incl. imports) => body index N - import_count "
      f"= N - {import_count}\n")
for base_name, base in bases.items():
    print(f"=== V8 offset base = '{base_name}' (file 0x{base:x}) ===")
    ok = True
    for n, o in frames:
        foff = base + o
        # find containing body by file offset
        hit = None
        for bi, (s, sz) in enumerate(bodies):
            if s <= foff < s + sz:
                hit = (bi, foff - s)
                break
        if hit is None:
            print(f"  func[{n}] 0x{o:x} -> file 0x{foff:x}: OUTSIDE any body")
            ok = False
            continue
        bi, delta = hit
        expected = n - import_count
        mark = "OK " if bi == expected else "XX "
        if bi != expected:
            ok = False
        print(f"  func[{n}] 0x{o:x} -> body {bi} (delta 0x{delta:x}, "
              f"size 0x{bodies[bi][1]:x}) expected {expected} {mark}")
    print(f"  => {'ALL CONSISTENT' if ok else 'INCONSISTENT'}\n")
