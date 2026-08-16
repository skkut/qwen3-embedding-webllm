#!/usr/bin/env python3
"""PATCH fn 1694's shape fn to accept prefill hidden states [b, s, h] instead
of the decode layout [b, 1, h].

ROOT CAUSE (established by static decode + runtime dumps):
The binder-generated shape fn for `fuse_add_norm_decode` validates the
DECODE tensor layout. For each of A/B/out/add ([b,s,h] tensors) it runs a
strides guard:

    if (strides_ptr != 0) {
      if (strides[2] != 1 || !(batch == 1 || strides[0] == 2560)) -> br_if N;
    }

With batch=5 and a contiguous prefill tensor [5,24,2560], strides =
[61440, 2560, 1]: strides[2]==1 passes, but strides[0]=61440 != 2560 and
batch != 1 -> the guard fires -> the per-arg error report (fn1662) ->
function returns -1. That -1 is what func 1299 (the VM dispatcher) sees,
and it throws "Program terminated with exit(1)".

The `shape[1] == 1` checks (4 sites, locals 18/10/13/16) would fire next
(observed shape[1]=24) once the guards are neutralized, so they are
neutralized too.

NEUTRALIZATIONS (all same-length byte patches):
  1. The 10 strides-guard br_ifs: `47 0d N` (i32.ne; br_if N) and
     `6f 45 0d N` (i32.or; i32.eqz; br_if N) for N = 1..5 ->
     the `0d N` becomes `1a 01` (drop; nop): the guard computes its
     condition, drops it, and falls through. (drop pops the condition
     exactly as br_if would, so the stack stays balanced.)
  2. The 4 shape[1] checks `20 <loc> 28 02 08 41 01 47 04 40`
     (i32.load shape[1]; i32.const 1; i32.ne; if) -> the `47` becomes
     `46` (i32.eq): `if (shape[1] == 1) { error }` never fires for any
     real prefill seq (s != 1), while staying a valid 1-byte swap.
     (The runtime never calls this shape fn with the decode layout.)

Everything else — entry type checks, null/data/byte_offset checks,
shape[0]==batch / shape[2]==2560 checks, descriptor writes, both fn370
lookups and both inner call_indirect dispatches — is untouched.

Usage: patch-seqany.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".seqany"
data = bytearray(open(path, "rb").read())
assert data[:4] == b"\x00asm"

BODY_DEF = 1683  # defined body index of module func 1694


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


def uleb_enc(v):
    o = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            o.append(b | 0x80)
        else:
            o.append(b)
            return bytes(o)


# --- 1. section walk to the code section ---
pos = 8
code_payload = code_size = None
code_size_leb_pos = None
while pos < len(data):
    sid = data[pos]
    sec_start = pos
    pos += 1
    size, size_end = uleb(data, pos)
    if sid == 10:
        code_payload, code_size = size_end, size
        code_size_leb_pos = (sec_start + 1, size_end)
        break
    pos = size_end + size
assert code_payload is not None

# --- 2. locate body 1683, measure locals header ---
p = code_payload
cnt, p = uleb(data, p)
size_leb_pos = body_start = body_end = None
for bi in range(cnt):
    size_leb_pos = p
    bs, p = uleb(data, p)
    if bi == BODY_DEF:
        body_start = p
        body_end = p + bs
        break
    p += bs
assert body_start is not None, f"body {BODY_DEF} not found"
ng, p = uleb(data, body_start)
for g in range(ng):
    nc, p = uleb(data, p)
    p += 1
code_start = body_start + (p - body_start)
code = bytearray(data[code_start:body_end])
print(f"body {BODY_DEF}: code 0x{code_start:x}..0x{body_end:x} ({len(code)} bytes)")


def find_count(pat, label):
    n = 0
    i = 0
    while True:
        i = code.find(pat, i)
        if i < 0:
            break
        n += 1
        i += 1
    print(f"  {label}: {n} x {pat.hex()}")
    return n


# --- 3. neutralize the strides-guard br_ifs ---
# first condition:  `i32.ne; br_if N`       (preceded by i32.const 1)
# second condition: `i32.or; i32.eqz; br_if N`  (i32.or == 0x72!)
# Depths 1,2,4,5 (A, B, out, add) have BOTH conditions; depth 3 (C) has
# only the first (its guard is `[C.strides+0] != 1 -> br_if 3`).
DROPNOP = bytes([0x1A, 0x01])  # drop; nop (same 2 bytes as br_if)
total = 0
for depth in (1, 2, 3, 4, 5):
    p1 = bytes([0x47, 0x0D, depth])   # i32.ne; br_if depth
    n1 = find_count(p1, f"guard br_if#{depth} (ne)")
    assert n1 == 1, f"guard#1 depth {depth}: expected 1, got {n1}"
    i = code.find(p1)
    code[i : i + len(p1)] = bytes([0x47]) + DROPNOP
    total += 1
    if depth == 3:
        continue  # C: single-condition guard
    p2 = bytes([0x72, 0x45, 0x0D, depth])  # i32.or; i32.eqz; br_if depth
    n2 = find_count(p2, f"guard br_if#{depth} (or-eqz)")
    assert n2 == 1, f"guard#2 depth {depth}: expected 1, got {n2}"
    i = code.find(p2)
    code[i : i + len(p2)] = bytes([0x72, 0x45]) + DROPNOP
    total += 1
print(f"  -> {total} strides-guard br_ifs neutralized (drop; nop)")

# --- 4. neutralize the 4 shape[1] == 1 checks ---
# `20 <loc> 28 02 08 41 01 47 04 40` : local.get <shape>; i32.load o=8;
#   i32.const 1; i32.ne; if   -> `47` (ne) becomes `46` (eq)
checks = [
    (bytes.fromhex("20 12 28 02 08 41 01 47 04 40"), "A  (local 18)"),
    (bytes.fromhex("20 0a 28 02 08 41 01 47 04 40"), "B  (local 10)"),
    (bytes.fromhex("20 0d 28 02 08 41 01 47 04 40"), "out (local 13)"),
    (bytes.fromhex("20 10 28 02 08 41 01 47 04 40"), "add (local 16)"),
]
for pat, label in checks:
    n = find_count(pat, "shape[1] check " + label)
    assert n == 1, f"{label}: expected 1, got {n}"
    i = code.find(pat)
    assert code[i + 7] == 0x47, f"{label}: 0x47 expected at i+7, got 0x{code[i+7]:02x}"
    code[i + 7] = 0x46  # i32.ne -> i32.eq
print("  -> 4 shape[1] checks neutralized (ne -> eq)")

# --- 5. splice back + rewrite size LEBs ---
new_body = bytes(data[body_start:code_start]) + code
old_len = body_end - size_leb_pos
new_len = len(uleb_enc(len(new_body))) + len(new_body)
delta = new_len - old_len
data[size_leb_pos:body_end] = uleb_enc(len(new_body)) + new_body
print(f"body {BODY_DEF}: delta {delta}")

cleb_pos, cleb_end = code_size_leb_pos
data[cleb_pos:cleb_end] = uleb_enc(code_size + delta)

open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
