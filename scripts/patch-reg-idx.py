#!/usr/bin/env python3
"""Patch the registration idx constants +1 in the qwen model wasm.

Root cause: each registration pairs a kernel name (pool string offset) with
the kernel's ELEM POSITION as the call_indirect table index, but the elem
segment declares table offset 1, so table[idx] = elem[idx-1] = the PREVIOUS
kernel. Reference builds (arctic) record offset-aware indices (pos+1); our
patched toolchain does not. Fix: add 1 to each registration's idx constant,
leaving the elem offset and every other table index untouched (so
emscripten's own absolute table indices stay valid).

Registration call shape in the F674C48 binary (verified at code off 0x7ab8c):
  41 <PO leb> 41 <IDX leb> 10 C2 02 1A      (call $322 = leb(322)=C2 02, drop)
The last registration stores instead of dropping: ... 10 C2 02 41 <addr> 36 00
(i32.store of the closure pointer). Scan accepts both tails.
"""
import sys


def read_leb(b, i):
    r = 0
    s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        if not (x & 0x80):
            return r, i
        s += 7


def write_leb(out, v):
    while True:
        x = v & 0x7F
        v >>= 7
        if v:
            out.append(x | 0x80)
        else:
            out.append(x)
            return


WASM, OUT = sys.argv[1], sys.argv[2]
b = bytearray(open(WASM, "rb").read())

# locate the code section (id 10)
i = 8
code_off = code_end = None
while i < len(b):
    sid = b[i]
    i += 1
    size, i = read_leb(b, i)
    if sid == 10:
        code_off = i - 1
        code_end = i + size
        break
    i += size
assert code_off is not None, "code section not found"
print(f"code section: {code_off}..{code_end}")

# scan for (i32.const PO)(i32.const IDX)(call 322), tails 1A(drop)/36(i32.store)
matches = []
i = code_off
while i < code_end - 5:
    if b[i] == 0x41:
        pool_off, j = read_leb(b, i + 1)
        if b[j] == 0x41:
            idx, k = read_leb(b, j + 1)
            if b[k] == 0x10 and b[k + 1] == 0xC2 and b[k + 2] == 0x02:
                tail = b[k + 3]
                if tail in (0x1A, 0x36):
                    matches.append((i, j, pool_off, idx, tail))
                    i = k + 4
                    continue
    i += 1

print(f"found {len(matches)} call sites")
# kernel registrations: second arg is a table index in the elem range
# (2274..2356). Excluded: (27082, 869) = emscripten-slot JS-export registration
# (offset-aware already, pool not in name region); (246777, 3098500) and
# (3077661, 249168) = library registration (second/first arg is a memory
# address near the library_bin, not a table index).
kernels = []
for pos, jpos, po, idx, tail in matches:
    tag = "kernel" if 2000 <= idx <= 10000 else "other"
    print(f"  code_off={pos:#x} pool_off={po} idx={idx} tail={'drop' if tail == 0x1A else 'store'} [{tag}]")
    if tag == "kernel":
        kernels.append((pos, jpos, po, idx, tail))

assert len(kernels) == 83, f"expected 83 kernel registrations, got {len(kernels)}"
k_idxs = [idx for _, _, _, idx, _ in kernels]
assert min(k_idxs) == 2274 and max(k_idxs) == 2356, f"idx range unexpected: {min(k_idxs)}..{max(k_idxs)}"
k_pools = [po for _, _, po, _, _ in kernels]
assert min(k_pools) > 240000 and max(k_pools) < 260000, f"pool range unexpected: {min(k_pools)}..{max(k_pools)}"
print(f"kernel idx range: {min(k_idxs)}..{max(k_idxs)}, pool range: {min(k_pools)}..{max(k_pools)}")

for pos, jpos, po, idx, tail in kernels:
    enc = bytearray()
    write_leb(enc, idx + 1)
    assert len(enc) == 2, f"leb length changed for idx {idx} ({enc.hex()})"
    b[jpos + 1] = enc[0]
    b[jpos + 2] = enc[1]

open(OUT, "wb").write(b)
print(f"patched {len(matches)} idx constants +1; wrote {OUT} ({len(b)} bytes)")
