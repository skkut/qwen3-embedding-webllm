#!/usr/bin/env python3
"""DIAGNOSTIC patch: dump the guard call's dispatch in body 1288.

body 1288 (module func 1299, the prefill closure wrapper) has its live
guard at code +0x1A8:

    i32.const 0
    local.get 4
    i32.load offset=0       ; args_ptr
    local.get 4
    i32.load offset=4       ; args_count
    local.get 3             ; ret_ptr
    local.get 0             ; closure
    i32.load offset=32      ; closure[32]  <-- the REAL callee's table slot
    call_indirect type=6 table=0
    if (result != 0) -> build Error{185472, ""} -> throw

This patch replaces the whole 22-byte sequence with `call 2442`, the new
appended function:

    (param closure args_ptr args_count ret_ptr) (result i32)
      - fd_writes the 4 values raw (4 LE bytes each = 16 bytes) to fd 2
      - executes the original call_indirect (0, args_ptr, count, ret_ptr)
        on table[closure[32]] and returns its result

So the smoke output reveals which table slot the wrapper dispatched to,
and with what args — the identity of the function that returned non-zero.

Usage: patch-guard-dump.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".guarddump"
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


# --- 1. section walk: type(1) / function(3) / code(10) + import count ---
pos = 8
import_count = 0
fn_payload = fn_size = None
code_payload = code_size = None
types = []
type6 = None
while pos < len(data):
    sid = data[pos]
    sec_start = pos
    pos += 1
    size, size_end = uleb(data, pos)
    payload = size_end
    if sid == 1:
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
            if ti == 6:
                type6 = (params, results)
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
                p += 1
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
        fn_payload, fn_size = payload, size
        fn_size_leb_pos = (sec_start + 1, size_end)
    elif sid == 10:
        code_payload, code_size = payload, size
        code_size_leb_pos = (sec_start + 1, size_end)
        break
    pos = payload + size

# find a (i32 x 5) -> i32 type for the appended function
new_type = None
for ti, (params, results) in enumerate(types):
    if params == [0x7F] * 5 and results == [0x7F]:
        new_type = ti
        break
print(f"type6={type6}  new-fn type = {new_type}")
assert new_type is not None, "no (i32 x 5) -> i32 type in type section"
fn_cnt, _ = uleb(data, fn_payload)
code_cnt, code_cnt_end = uleb(data, code_payload)
print(f"import_count={import_count}  fn count={fn_cnt}  code count={code_cnt}  "
      f"type6={type6}")
assert fn_cnt == code_cnt == 2431, (fn_cnt, code_cnt)
new_fn = import_count + fn_cnt  # 2442

# --- 2. find body 1288's code start (locals-skip) ---
p = code_payload
cnt, p = uleb(data, p)
for bi in range(cnt):
    bs, p = uleb(data, p)
    if bi == 1288:
        body_start = p
        body_end = p + bs
        break
    p += bs
ng, p = uleb(data, body_start)  # locals groups
for _ in range(ng):
    c, p = uleb(data, p)
    p += 1  # valtype
code_start = p

# --- 3. find + patch the guard's call_indirect ---
# full 22-byte sequence anchor (const 0 .. call_indirect), then patch only
# the trailing `11 06 00` (3 bytes) -> `call 2442` (3 bytes). At that point
# the stack is [0, args_ptr, count, ret_ptr, closure[32]] — exactly the
# 5 params of the new function — so validation stays clean.
anchor = bytes.fromhex("410020042802002004280204200320002802201106000440")
hits = [i for i in range(len(data) - len(anchor))
        if data[i : i + len(anchor)] == anchor]
print(f"anchor hits: {['0x%x' % h for h in hits]}")
assert len(hits) == 1, hits
site = hits[0] + 22 - 3  # the call_indirect itself
guard_off = site - code_start
print(f"call_indirect at code +0x{guard_off:x}, file 0x{site:x}")
assert code_start <= site <= body_end - 3
assert data[site : site + 3] == b"\x11\x06\x00"

call_bytes = b"\x10" + uleb_enc(new_fn)
assert len(call_bytes) == 3, call_bytes.hex()
data[site : site + 3] = call_bytes  # call_indirect -> call 2442

# --- 4. append function (type 6) + body ---
assert data[fn_payload] == 0xFF and data[fn_payload + 1] == 0x12
data[fn_payload] = 0x80  # count 2432
data[fn_payload + 1] = 0x13
fn_sec_end = fn_payload + fn_size
data[fn_sec_end:fn_sec_end] = uleb_enc(new_type)  # appended fn's typeidx
fn_leb_pos, fn_leb_end = fn_size_leb_pos
data[fn_leb_pos:fn_leb_end] = uleb_enc(fn_size + len(uleb_enc(new_type)))

# re-walk: fresh code-section offsets after the +1 shift
pos = 8
code_payload = code_size = None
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

body = bytes.fromhex(
    "01 02 7f"                    # locals: 1 group, 2 x i32 (frame, iov)
    # frame = sp-36
    "23 00 41 24 6b 22 05 24 00"
    # payload: 5 LE i32s = a0(0), args_ptr, count, ret_ptr, closure[32]
    "20 05 20 00 36 02 00"
    "20 05 20 01 36 02 04"
    "20 05 20 02 36 02 08"
    "20 05 20 03 36 02 0c"
    "20 05 20 04 36 02 10"
    # iov = frame+20: [iov+0]=frame, [iov+4]=20
    "20 05 41 14 6a 21 06"
    "20 06 20 05 36 02 00"
    "20 06 41 14 36 02 04"
    # fd_write(2, iov, 1, iov+8); drop
    "41 02 20 06 41 01 20 06 41 08 6a 10 05 1a"
    # restore sp
    "20 05 41 24 6a 24 00"
    # original dispatch: (0, args_ptr, count, ret_ptr) on table[closure[32]]
    "20 00 20 01 20 02 20 03 20 04 11 06 00"
    "0b"
)
print(f"guard-dump body: {len(body)} bytes")

assert data[code_payload] == 0xFF and data[code_payload + 1] == 0x12
data[code_payload] = 0x80
data[code_payload + 1] = 0x13
code_end = code_payload + code_size
data[code_end:code_end] = uleb_enc(len(body)) + body
cl_leb_pos, cl_leb_end = code_size_leb_pos
data[cl_leb_pos:cl_leb_end] = uleb_enc(code_size + 1 + len(body))

open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
