#!/usr/bin/env python3
"""Decode the func-1694 descriptor dump (288 bytes) from a smoke log.

Payload layout (from patch-descdump.py):
  [0..95]    96 raw bytes at args_ptr  -> 5 entries {F_t @16t, S_t @16t+8}
  [96..255]  5 x 32 bytes at S_t       -> per-tensor shape struct
             (fields: [S+0] dim0, [S+8] dim1, [S+20] shape ptr, [S+24] strides)
  [256..287] 32 bytes at [args+20]     -> the X struct (checks [X+8]==1, [X+16]==2560)

Flags which of func 1694's validations would fail:
  - F_t <= 63 and not in {0,4,7}              -> "expected Tensor" (bad data ptr)
  - [S_t+24] != 0                             -> non-NULL strides (must be NULL or *st==1)
  - [X+8] != 1, [X+16] != 2560                -> "Invalid ..., expected 1/2560"
  - i64 at [args+32] != 0                     -> "Invalid add.byte_offset, expected 0"

Usage: decode-descdump.py <logfile>
"""
import re
import json
import sys

log = open(sys.argv[1], encoding="utf-8", errors="replace").read()
dumps = []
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
    if len(raw) >= 288:
        dumps.append(raw)

print(f"{len(dumps)} descriptor dumps found")
if not dumps:
    sys.exit(1)

for n, raw in enumerate(dumps):
    d = raw[:288]
    print(f"===== dump {n} =====")

    def i32(o):
        return int.from_bytes(d[o : o + 4], "little", signed=False)

    print("--- 5 entries (16-byte stride) ---")
    for t in range(5):
        f = i32(16 * t)
        s = i32(16 * t + 8)
        tag = ""
        if f <= 63:
            ok = (f <= 7) and ((1 << f) & 145)
            tag = f"  <-- SMALL FLAG ({'ok' if ok else 'BAD DATA PTR'})"
        if f == 0xFFFFFFC6:  # -58
            tag = f"  <-- -58 sentinel: S_t = raw+24 = {s + 24:#x}"
        print(f"  t{t} ({'ABCD'[t] if t < 4 else 'add'}): F=0x{f:08x} S=0x{s:08x}{tag}")

    print("--- per-tensor shape structs (32B at S_t) ---")
    for t in range(5):
        s = i32(16 * t + 8)
        base = 96 + 32 * t
        dim0 = int.from_bytes(d[base : base + 4], "little")
        dim1 = int.from_bytes(d[base + 8 : base + 12], "little")
        shp = int.from_bytes(d[base + 20 : base + 24], "little")
        strd = int.from_bytes(d[base + 24 : base + 28], "little")
        extra = ""
        if strd:
            extra = "  <-- NON-NULL strides"
        print(f"  {'ABCD'[t] if t < 4 else 'add'}: [S+0]={dim0} [S+8]={dim1} "
              f"[S+20] shape=0x{shp:08x} [S+24] strides=0x{strd:08x}{extra}")
        print(f"       raw: {d[base:base + 32].hex(' ')}")

    print("--- X struct (32B at [args+20]) ---")
    xb = 256
    print(f"  [X+0]={int.from_bytes(d[xb:xb+4], 'little')}  [X+4]={int.from_bytes(d[xb+4:xb+8], 'little')}"
          f"  [X+8]={int.from_bytes(d[xb+8:xb+12], 'little')}  [X+12]={int.from_bytes(d[xb+12:xb+16], 'little')}")
    print(f"  [X+16]={int.from_bytes(d[xb+16:xb+20], 'little')}  [X+20]={int.from_bytes(d[xb+20:xb+24], 'little')}"
          f"  [X+24]={int.from_bytes(d[xb+24:xb+28], 'little')}  [X+28]={int.from_bytes(d[xb+28:xb+32], 'little')}")
    bo = int.from_bytes(d[32:40], "little")
    print(f"  i64@[args+32] (add.byte_offset) = {bo}  {'OK' if bo == 0 else '<-- NONZERO'}")

    print("--- check status ---")
    ok = True
    for t in range(5):
        f = i32(16 * t)
        if f <= 63 and not (f <= 7 and ((1 << f) & 145)):
            print(f"  FAIL: t{t} data-ptr flag 0x{f:x}")
            ok = False
    s0 = i32(8)
    strd = int.from_bytes(d[96 + 24 : 96 + 28], "little")
    if strd:
        print(f"  note: A.strides = 0x{strd:08x} (need NULL or *strides==1)")
    x8 = int.from_bytes(d[256 + 8 : 256 + 12], "little")
    x16 = int.from_bytes(d[256 + 16 : 256 + 20], "little")
    if x8 != 1:
        print(f"  FAIL: X[8]={x8} != 1  (the 'expected 1' check)")
        ok = False
    if x16 != 2560:
        print(f"  FAIL: X[16]={x16} != 2560  (the 'expected 2560' check)")
        ok = False
    print("VERDICT:", "all known checks pass" if ok else "see FAIL lines")
