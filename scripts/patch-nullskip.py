#!/usr/bin/env python3
"""PATCH fn 1694's shape fn to tolerate null output handles (out/add).

Root cause (established): web-llm 0.2.84's op dispatcher (func 1299) invokes
the shape fn for `fuse_add_norm_decode(A,B,C,out,add)` with out/add entries
{F=0, S=0} (the runtime never pre-allocates outputs). The binder-generated
wrapper validates ALL params unconditionally (tvm_ffi_binder.cc:697
EmitTypeIndexCheck) -> out's null check fires ->
"Mismatched type on argument #3 ... expected Tensor" -> fn1661 -> -1 ->
"Program terminated with exit(1)".

The shape phase additionally dereferences the out/add descriptors into
locals 12-17 and validates them (shape[0..2], strides, device_id,
byte_offset, data). With S=0 those derefs hit the object at memory[0..48]
(data section) and fail. The p0 descriptor writes store out/add data ptrs
(locals 14/17) into entries t3/t4; the dispatcher allocates output storage
when it sees {F=0, S=0}.

This patch (body 1683 = module func 1694):
  A/B. wraps the per-tensor out/add check groups in skip blocks
       (block; local.get <h>; i32.eqz; br_if 0; ...; end), bumping the
       inner error brs (br 1 -> br 2)
  C.   replaces the out/add shape-phase local loads (locals 12-17) with
       `i32.const 0; local.set N` so every downstream check's guard skips
  D.   wraps the ten shape-phase out/add checks in the same skip blocks
       (guard on the dereferenced local; error br 6 -> br 7)
  E.   guards the out/add data checks on the zeroed data locals
       (insert `local.get N; i32.eqz; br_if 0` at the block start)

All A/B/C input checks, the p0 descriptor writes, both fn370 calls, both
call_indirect dispatches and the success path are untouched.

Usage: patch-nullskip.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".nullskip"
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
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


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
hdr_len = p - body_start
code_start = body_start + hdr_len
print(f"body {BODY_DEF}: size LEB @0x{size_leb_pos:x}, code 0x{code_start:x}..0x{body_end:x}, "
      f"locals header {hdr_len} B, original code {body_end - code_start} B")

code = bytearray(data[code_start:body_end])


def find_once(pat, label):
    i = code.find(pat)
    assert i >= 0, f"{label}: pattern {pat.hex()} not found"
    assert code.find(pat, i + 1) < 0, f"{label}: pattern {pat.hex()} NOT UNIQUE"
    return i


def wrap_group(pat_start, pat_end, guard_bytes, label):
    """Wrap the byte range [pat_start .. pat_end) in a skip guard block.

    Inserts `block; <guard>;` before the range, `end` after it, and bumps
    every `br 1` inside to `br 2`. pat_end is a pattern whose occurrence
    starts the next region."""
    s = find_once(pat_start, label + " start")
    e = find_once(pat_end, label + " end")
    region = bytearray(code[s:e])
    nbr = region.count(b"\x0c\x01")
    assert nbr >= 3, f"{label}: expected >=3 br-1 error brs, found {nbr}"
    wrapped = guard_bytes + region + b"\x0b"
    wrapped = wrapped.replace(b"\x0c\x01", b"\x0c\x02")
    code[s:e] = wrapped
    print(f"{label}: wrapped {len(region)} B group with {nbr} br bumps")


# --- A. wrap the out per-tensor group ---
# The add null check `20 01 45 04 40` is not unique (the entry args-null
# check uses the same bytes); disambiguate by the err-const sequence that
# follows (`41 06` = arg-index string for add's sig, vs `41 04` for args).
ADD_NULL = b"\x20\x01\x45\x04\x40\x41\xa4\xba\x0c\x41\x06\x41\xf0\xbb\x0c\x41\xfc\xc4\x0c"
SHAPE_START = b"\x20\x02\x28\x02\x14\x22\x12\x29\x03\x00\x22\x17"
wrap_group(b"\x20\x05\x45\x04\x40", ADD_NULL,
           b"\x02\x40\x20\x05\x45\x0d\x00", "out group")

# --- B. wrap the add per-tensor group ---
wrap_group(ADD_NULL, SHAPE_START,
           b"\x02\x40\x20\x01\x45\x0d\x00", "add group")

# --- C. zero locals 12-17 (out/add shape-phase locals) ---
zeros = [
    (b"\x20\x05\x28\x02\x18\x21\x0c", b"\x41\x00\x21\x0c"),  # 12 = out.strides
    (b"\x20\x05\x28\x02\x14\x21\x0d", b"\x41\x00\x21\x0d"),  # 13 = out.shape
    (b"\x20\x05\x28\x02\x00\x21\x0e", b"\x41\x00\x21\x0e"),  # 14 = out.data
    (b"\x20\x01\x28\x02\x18\x21\x0f", b"\x41\x00\x21\x0f"),  # 15 = add.strides
    (b"\x20\x01\x28\x02\x14\x21\x10", b"\x41\x00\x21\x10"),  # 16 = add.shape
    (b"\x20\x01\x28\x02\x00\x21\x11", b"\x41\x00\x21\x11"),  # 17 = add.data
]
for old, new in zeros:
    i = find_once(old, "zero local " + new[-1:].hex())
    code[i : i + len(old)] = new
print("locals 12-17 zeroed (out/add shape-phase derefs eliminated)")

# --- D. wrap the ten shape-phase out/add checks ---
# (check-start pattern, guard local) — guard = `block; local.get <loc>;
#  i32.eqz; br_if 0`, close = `end` after the check's `br 6; end`,
#  error br bumped 6 -> 7. Ground truth (bytes-at.py on the baseline):
#  compares are i32.ne (0x47) / i64.ne (0x52); the byte_offset checks
#  read the handle local via i64.load o=0x20.
checks = [
    (b"\x20\x0d\x28\x02\x00\x20\x06\x47\x04\x40", 0x0D, "out.shape[0]==batch"),
    (b"\x20\x05\x28\x02\x08\x20\x07\x47\x04\x40", 0x05, "out.device_id==A"),
    (b"\x20\x10\x28\x02\x00\x20\x06\x47\x04\x40", 0x10, "add.shape[0]==batch"),
    (b"\x20\x01\x28\x02\x08\x20\x07\x47\x04\x40", 0x01, "add.device_id==A"),
    (b"\x20\x0d\x28\x02\x08\x41\x01\x47\x04\x40", 0x0D, "out.shape[1]==1"),
    (b"\x20\x0d\x28\x02\x10\x41\x80\x14\x47\x04\x40", 0x0D, "out.shape[2]==2560"),
    (b"\x20\x05\x29\x03\x20\x42\x00\x52\x04\x40", 0x05, "out.byte_offset==0"),
    (b"\x20\x10\x28\x02\x08\x41\x01\x47\x04\x40", 0x10, "add.shape[1]==1"),
    (b"\x20\x10\x28\x02\x10\x41\x80\x14\x47\x04\x40", 0x10, "add.shape[2]==2560"),
    (b"\x20\x01\x29\x03\x20\x42\x00\x52\x04\x40", 0x01, "add.byte_offset==0"),
]
for pat, loc, label in checks:
    i = find_once(pat, "check " + label)
    code[i:i] = bytes([0x02, 0x40, 0x20, loc, 0x45, 0x0D, 0x00])
    j = code.find(b"\x0c\x06\x0b", i)
    assert j >= 0, f"check {label}: no 'br 6; end' after start"
    code[j + 1] = 0x07  # br 6 -> br 7
    code[j + 2 : j + 2] = b"\x0b"  # close the guard block
    print(f"guarded {label}")

# --- E. guard the out/add data checks (insert data-null guard at block start) ---
# Ground truth: the block is `02 40 | local.get 6; i32.eqz; br_if 0 |
#  local.get 14/17; br_if 0 | err consts; call fn1661; br 6; end` — the
#  data local uses a BARE br_if (no i32.eqz). Prepend `local.get N;
#  i32.eqz; br_if 0` so a zeroed data local skips the block.
E1 = b"\x02\x40\x20\x06\x45\x0d\x00\x20\x0e\x0d\x00"
E1n = b"\x02\x40\x20\x0e\x45\x0d\x00" + b"\x20\x06\x45\x0d\x00\x20\x0e\x0d\x00"
i = find_once(E1, "out data check")
code[i : i + len(E1)] = E1n
print("guarded out.data check")

E2 = b"\x02\x40\x20\x06\x45\x0d\x00\x20\x11\x0d\x00"
E2n = b"\x02\x40\x20\x11\x45\x0d\x00" + b"\x20\x06\x45\x0d\x00\x20\x11\x0d\x00"
i = find_once(E2, "add data check")
code[i : i + len(E2)] = E2n
print("guarded add.data check")

# --- 3. splice back + rewrite size LEBs ---
new_body = bytes(data[body_start:code_start]) + code
old_len = body_end - size_leb_pos
new_len = len(uleb_enc(len(new_body))) + len(new_body)
delta = new_len - old_len
data[size_leb_pos:body_end] = uleb_enc(len(new_body)) + new_body
print(f"body {BODY_DEF}: {body_end - code_start} -> {len(code)} code bytes, delta {delta}")

cleb_pos, cleb_end = code_size_leb_pos
data[cleb_pos:cleb_end] = uleb_enc(code_size + delta)

open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
