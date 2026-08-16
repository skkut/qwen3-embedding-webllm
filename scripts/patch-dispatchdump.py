#!/usr/bin/env python3
"""DIAGNOSTIC patch: dump func 1299's call_indirect dispatch (the embed
shape-function dispatch).

func 1299 (module index; defined body #1288) is the VM dispatcher: it calls
`call_indirect type6` with stack [0, [v4+0], [v4+4], v3, [v0+32]] where
v0 = closure, v4 = args struct, v3 = ret ptr, and [closure+32] = table index.
If the callee returns nonzero, 1299 stores the HARDCODED error code 185472
and throws via fn1859.

We splice TWO calls to an appended dump fn (type (i32,i32,i32,i32)->(),
  A) before the dispatch (result slot = 0): dumps table index, args struct,
     ret ptr + 0
  B) after the dispatch (result tee'd to local 6, then restored): dumps the
     callee's return code
The dump payload (24 bytes) at f+16..39: [table_idx, 0, args_ptr, count,
ret_ptr, result]; iov at f+40; nwritten at f+48; frame 64 (f = sp-64).

Frame safety: the dump frame is [sp-64, sp) below 1299's current sp; the
args buffer for the dispatch lives above 1299's frame (heap/stack region
frame+88+), so no overlap. Body 1288's locals are extended 2->3 (adds local
6) in place.

Usage: patch-dispatchdump.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".dispatchdump"
data = bytearray(open(path, "rb").read())
assert data[:4] == b"\x00asm"

BODY_DEF = 1288      # defined body index of module func 1299
SEQ_A_POS = 0x01a5   # code offset (after locals header) of `i32.const 0` before dispatch
SEQ_B_POS = 0x01bb   # code offset of `if` right after call_indirect
# seq A: closure, v4, v3, dummy 0, call <new_fn>    (stack empty before it)
SEQ_A = bytes.fromhex("20 00 20 04 20 03 41 00")
# seq B: tee 6 (result stays on stack + saved for the dump arg), closure,
# v4, v3, result, call <new_fn>. NO trailing local.get 6 — tee already
# pushes the value back, so a reload would duplicate it (fallthru stack
# error). The call index is appended after new_fn is computed (it moved
# between builds — was 2442 in the desc3 build, 2441 in the baseline-based
# nullskip build).
SEQ_B = bytes.fromhex("22 06 20 00 20 04 20 03 20 06")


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


# --- 1. section walk ---
pos = 8
import_count = 0
fn_payload = fn_size = fn_size_leb_pos = None
code_payload = code_size = code_size_leb_pos = None
types = []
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

# dump fn type: (i32,i32,i32,i32)->() = func 1299's own type (typeidx 1)
for ti, (params, results) in enumerate(types):
    if params == [0x7F, 0x7F, 0x7F, 0x7F] and results == []:
        new_type = ti
        break
else:
    raise SystemExit("no (i32x4)->() type found")
print(f"appended-fn typeidx = {new_type}")

fn_cnt, _ = uleb(data, fn_payload)
code_cnt, _ = uleb(data, code_payload)
assert fn_cnt == code_cnt
new_fn = import_count + fn_cnt
print(f"import_count={import_count} fn count={fn_cnt} -> new function index = {new_fn}")
call_bytes = b"\x10" + uleb_enc(new_fn)
SEQ_A += call_bytes
SEQ_B += call_bytes

# --- 2. locate body 1288 ---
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
assert body_start is not None
print(f"body {BODY_DEF}: size LEB at 0x{size_leb_pos:x}, code 0x{body_start:x}..0x{body_end:x} ({bs} bytes)")
assert data[body_start : body_start + 3] == b"\x01\x02\x7f", \
    "unexpected locals header: " + data[body_start : body_start + 3].hex()

# --- 3. rebuild body 1288: locals 2->3, insert SEQ_A and SEQ_B ---
code = bytes(data[body_start + 3 : body_end])
assert len(code) > SEQ_B_POS
new_code = b"\x01\x03\x7f" + code[:SEQ_A_POS] + SEQ_A + \
           code[SEQ_A_POS:SEQ_B_POS] + SEQ_B + code[SEQ_B_POS:]
old_len = body_end - size_leb_pos
new_len = len(uleb_enc(len(new_code))) + len(new_code)
delta = new_len - old_len
print(f"body rebuild: +{len(SEQ_A)}+{len(SEQ_B)}B inserts, delta {delta}")
data[size_leb_pos:body_end] = uleb_enc(len(new_code)) + new_code

# --- 4. append the function to the fn section ---
old_cnt_leb = uleb_enc(fn_cnt)
data[fn_payload : fn_payload + len(old_cnt_leb)] = uleb_enc(fn_cnt + 1)
fn_sec_end = fn_payload + fn_size
data[fn_sec_end:fn_sec_end] = uleb_enc(new_type)
fleb_pos, fleb_end = fn_size_leb_pos
data[fleb_pos:fleb_end] = uleb_enc(fn_size + len(uleb_enc(new_type)))

# --- 5. build the appended dump body (frame 64, payload 24B at f+16) ---
# locals: 1 group, 1 x i32 (4 = f)
body = bytearray.fromhex("01 01 7f")
# f = sp - 64 ; sp = f
body += bytearray.fromhex("23 00 41 40 6b 22 04 24 00")
# [f+16] = [closure+32]  (table index)
body += bytearray.fromhex("20 04 41 10 6a 20 00 41 20 6a 28 02 00 36 02 00")
# [f+20] = 0
body += bytearray.fromhex("20 04 41 14 6a 41 00 36 02 00")
# [f+24] = [v4+0]  (args_ptr)
body += bytearray.fromhex("20 04 41 18 6a 20 01 28 02 00 36 02 00")
# [f+28] = [v4+4]  (count)
body += bytearray.fromhex("20 04 41 1c 6a 20 01 41 04 6a 28 02 00 36 02 00")
# [f+32] = v3  (ret_ptr)
body += bytearray.fromhex("20 04 41 20 6a 20 02 36 02 00")
# [f+36] = result
body += bytearray.fromhex("20 04 41 24 6a 20 03 36 02 00")
# iov at f+40: [iov+0] = f+16, [iov+4] = 24
body += bytearray.fromhex("20 04 41 28 6a 20 04 41 10 6a 36 02 00")
body += bytearray.fromhex("20 04 41 28 6a 41 18 36 02 04")
# fd_write(2, iov, 1, nwritten@f+48); drop
body += bytearray.fromhex("41 02 20 04 41 28 6a 41 01 20 04 41 30 6a 10 05 1a")
# sp = f + 64
body += bytearray.fromhex("20 04 41 40 6a 24 00")
body.append(0x0B)
print(f"dump body: {len(body)} bytes")

# --- 6. re-walk for the code section (offsets shifted by fn insert) ---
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

old_cnt_leb = uleb_enc(code_cnt)
data[code_payload : code_payload + len(old_cnt_leb)] = uleb_enc(code_cnt + 1)
code_end = code_payload + code_size + delta
data[code_end:code_end] = uleb_enc(len(body)) + body
cleb_pos, cleb_end = code_size_leb_pos
code_delta = delta + (len(uleb_enc(code_cnt + 1)) - len(uleb_enc(code_cnt))) \
    + len(uleb_enc(len(body))) + len(body)
data[cleb_pos:cleb_end] = uleb_enc(code_size + code_delta)

open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
