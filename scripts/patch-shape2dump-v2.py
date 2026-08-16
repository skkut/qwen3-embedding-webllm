#!/usr/bin/env python3
"""DIAGNOSTIC patch v2: dump the shape_func2 argument descriptor safely.

v1 (patch-shape2-dump.py) spliced the dump inline at body 1808's entry with
the payload at frame+0..95. That was WRONG: the frame's params/locals live at
frame+0..15 AND the caller's args buffer sits ~88 bytes above the frame, so
the payload (a) clobbered its own locals mid-dump and (b) its iov landed on
the descriptor's device_id/ndim fields -> fd_write got {ptr=1, len=0x305CF0}
-> a 3.2 MB dump of raw memory = the 1.7M-line mojibake flood in the log.

v2 fixes it by appending a SEPARATE function (own frame, frame-relative
payload at frame+16..111, iov at frame+112, nwritten at frame+120, frame
size 160) and replacing body 1808's first code bytes with a call to it.
Nothing touches the args buffer; body 1808's validation then runs on the
PRISTINE descriptor (no guard-dump in this build), so the dump reveals the
true failing check.

Payload layout (96 bytes):
  +0..63   64 raw bytes at args_ptr   (the DLTensor-like descriptor + overrun)
  +64..95  32 raw bytes at [args_ptr+20]  (the shape vector, 4 x i64)

Usage: patch-shape2dump-v2.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".shape2v2"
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


# --- 1. section walk: type(1) / function(3) / code(10), import count ---
pos = 8
import_count = 0
fn_payload = fn_size = None
fn_size_leb_pos = None
code_payload = code_size = None
code_size_leb_pos = None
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

# type for the appended function: (i32) -> ()
new_type = None
for ti, (params, results) in enumerate(types):
    if params == [0x7F] and results == []:
        new_type = ti
        break
print(f"appended-fn typeidx = {new_type} ({types[new_type] if new_type is not None else None})")
assert new_type is not None, "no (i32)->() type in type section"

fn_cnt, _ = uleb(data, fn_payload)
code_cnt, _ = uleb(data, code_payload)
print(f"import_count={import_count} fn count={fn_cnt} code count={code_cnt}")
assert fn_cnt == code_cnt
new_fn = import_count + fn_cnt
print(f"new function index = {new_fn}")

# --- 2. locate body 1808 (track the size LEB start) ---
p = code_payload
cnt, p = uleb(data, p)
size_leb_pos = body_start = body_end = None
for bi in range(cnt):
    size_leb_pos = p
    bs, p = uleb(data, p)
    if bi == 1808:
        body_start = p
        body_end = p + bs
        break
    p += bs
assert body_start is not None
print(f"body 1808: size LEB at 0x{size_leb_pos:x}, code 0x{body_start:x}..0x{body_end:x}")
ng, p = uleb(data, body_start)
print(f"locals groups: {ng}")
assert ng == 0

# --- 3. build the appended dump body ---
# Function signature (i32)->(): param a = local 0. Locals: 1 group, 3 x i32
# -> f = local 1, iov = local 2, s = local 3. (Numbering was 4/5/6 in the
# inline-splice design where body 1808 had 5 params + 2 locals; a standalone
# function's indices restart at 0.)
body = bytearray.fromhex("01 03 7f")
# f = sp - 160 ; sp = f
body += bytearray.fromhex("23 00 41 a0 01 6b 22 01 24 00")
# 16 x i32: [f+16+4i] = [a+4i]   (a = local 0)
for i in range(16):
    body += bytes.fromhex("20 01 41 %02x 6a" % (16 + 4 * i))
    body += bytes.fromhex("20 00")
    if i:
        body += bytes.fromhex("41 %02x 6a" % (4 * i))
    body += bytes.fromhex("28 02 00 36 02 00")
# s = [a+20] -> local 3  (0x21 = local.SET, not 0x22 tee — tee would leave
# the value on the stack and the function would fallthru with 1 element)
body += bytes.fromhex("20 00 41 14 6a 28 02 00 21 03")
# 4 x i64: [f+80+8i] = [s+8i]  (i64.load = 0x29, local.set = 0x21)
for i in range(4):
    body += bytes.fromhex("20 01 41 %02x 6a" % (80 + 8 * i))
    body += bytes.fromhex("20 03")
    if i:
        body += bytes.fromhex("41 %02x 6a" % (8 * i))
    body += bytes.fromhex("29 03 00 37 03 00")
# iov at f+112: [iov+0] = f+16, [iov+4] = 96
body += bytes.fromhex("20 01 41 70 6a 21 02")
body += bytes.fromhex("20 02 20 01 41 10 6a 36 02 00")
body += bytes.fromhex("20 02 41 60 36 02 04")
# fd_write(2, iov, 1, nwritten@f+120); drop
body += bytes.fromhex("41 02 20 02 41 01 20 01 41 78 6a 10 05 1a")
# sp = f + 160
body += bytes.fromhex("20 01 41 a0 01 6a 24 00")
body.append(0x0B)
print(f"dump body: {len(body)} bytes")

# --- 4. splice the call into body 1808: `local.get 1 / call new_fn` ---
# Body layout is: size LEB | locals vector | instructions. The splice must
# preserve the `00` locals byte FIRST, then the call, then the original
# instructions. (Two wrong attempts: (a) dropping the locals byte entirely,
# (b) appending it after the call — both made the decoder read `20 01 10` as
# locals groups -> "invalid value type 0x10" -> Compiling function #1819
# failed.)
call_seq = b"\x20\x01" + b"\x10" + uleb_enc(new_fn)
assert data[body_start] == 0x00
old_code = bytes(data[body_start:body_end])
new_code = old_code[:1] + call_seq + old_code[1:]
old_len = body_end - size_leb_pos
new_len = len(uleb_enc(len(new_code))) + len(new_code)
delta = new_len - old_len
print(f"body splice: {len(call_seq)}B call at 0x{body_start:x}, delta {delta}")
data[size_leb_pos:body_end] = uleb_enc(len(new_code)) + new_code

# --- 5. append the function to the fn section ---
old_cnt_leb = uleb_enc(fn_cnt)
data[fn_payload : fn_payload + len(old_cnt_leb)] = uleb_enc(fn_cnt + 1)
fn_sec_end = fn_payload + fn_size
data[fn_sec_end:fn_sec_end] = uleb_enc(new_type)
fleb_pos, fleb_end = fn_size_leb_pos
data[fleb_pos:fleb_end] = uleb_enc(fn_size + len(uleb_enc(new_type)))

# --- 6. re-walk for the code section (offsets shifted by the fn insert) ---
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
# NOTE: the body-1808 splice above already GREW the section content by
# `delta`, but the declared code_size is still the original. The append
# must go at the TRUE content end = declared end + delta, otherwise the
# last original body gets split by the insert.
code_end = code_payload + code_size + delta
data[code_end:code_end] = uleb_enc(len(body)) + body
cleb_pos, cleb_end = code_size_leb_pos
code_delta = delta + (len(uleb_enc(code_cnt + 1)) - len(uleb_enc(code_cnt))) \
    + len(uleb_enc(len(body))) + len(body)
data[cleb_pos:cleb_end] = uleb_enc(code_size + code_delta)

open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
