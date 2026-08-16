#!/usr/bin/env python3
"""DIAGNOSTIC patch: relax func 1299's ret pre-init check (two-byte LEB fix).

1299 = the FromPacked closure (LibraryModuleObj::GetFunction, tvm-ffi
library_module.cc:51-56): `TVM_FFI_ICHECK_LT(rv->type_index(), kTVMFFIStaticObjectBegin)`
compiles to `local.get 3 i32.load local.tee 5 i32.const 64 i32.ge_s if -> throw`.

NOTE: the compiler emitted `i32.const 64` as a TWO-byte LEB (`41 c0 00`), NOT
the single-byte `41 40` — the original version of this script searched for
`41 40 4a` and failed. Verified 2026-08-15: body 1288 of qwen-regidx.wasm
starts with the closure's frame-16 prologue and contains
`20 03 28 02 00 22 05 41 c0 00 4e 04 40`.

The ret slot (frame[96] of the caller 893) is pre-stored {0,0} on every path,
yet the check fires with 68. This patch replaces `local.get 5; i32.const 64;
i32.ge_s` (6 bytes: 20 05 41 c0 00 4e) with the never-firing, stack-height-safe
sequence `i32.const 0; i32.lt_s; i32.const 0; i32.lt_s` (6 bytes: 41 00 48
41 00 48) — result is always 0, so the `if` never enters the throw branch and
the kernel call proceeds. We can then see what actually happens next.

Usage: patch-1299-check.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".check-relaxed"
data = bytearray(open(path, "rb").read())
assert data[:4] == b"\x00asm"


def uleb(data, p):
    v = 0
    sh = 0
    while True:
        b = data[p]
        p += 1
        v |= (b & 0x7F) << sh
        sh += 7
        if not (b & 0x80):
            return v, p


# --- walk sections; count func imports properly (all kinds) ---
pos = 8
import_count = 0
code_off = None
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, pos = uleb(data, pos)
    if sid == 2:
        cnt, p = uleb(data, pos)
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
    elif sid == 10:
        code_off = pos
        break
    pos += size

assert code_off is not None
cnt, p = uleb(data, code_off)
bodies = []
for _ in range(cnt):
    body_size, p = uleb(data, p)
    bodies.append((p, body_size))
    p += body_size

target = 1299 - import_count
print(f"import_count={import_count}  func 1299 = code body {target}  "
      f"({len(bodies)} bodies)")
start, size = bodies[target]
body = bytes(data[start : start + size])

# local.tee 5 ; i32.const 64(two-byte leb) ; i32.ge_s
pat = bytes.fromhex("220541C0004E")
i = body.find(pat)
if i < 0:
    print("PATTERN NOT FOUND in body 1299")
    print("first 32 bytes of body:", body[:32].hex(" "))
    sys.exit(1)
print(f"check at body+0x{i:x} (file 0x{start + i:x}): {body[i:i + 10].hex()}")

# replace with never-firing, stack-safe: drop val; i32.const 0; i32.const 0;
# i32.lt_s  -> result always 0 (false), if-condition never taken.
rep = bytes.fromhex("1A4100410048")
assert len(rep) == len(pat)
data[start + i : start + i + len(pat)] = rep
open(out, "wb").write(data)
print(f"patched  {pat.hex()}  ->  {rep.hex()}")
print(f"wrote    {out}")
