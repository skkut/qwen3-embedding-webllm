#!/usr/bin/env python3
"""DIAGNOSTIC patch: dump func 1694's true argument descriptor at entry.

Func 1694 (defined body #1683) is the shape function for
`fuse_add_norm_decode(A,B,C,out,add)` — the 5th dispatch in the embed path
(dispatch dump proved table[2291] -> 1694, count=5, result=-1). Static decode
of body 1683 shows the args buffer layout: 5 entries at 16-byte stride
{F_t @ [args+16t], S_t @ [args+16t+8]} where F_t is a data ptr (with a -58
sentinel meaning S_t = raw+24) and S_t is a POINTER to a shape struct with
fields at +0, +8, +20, +24. The validation checks include [X+8]==1 and
[X+16]==2560 on X = [args+20].

This patch splices `local.get 1 / call <newfn>` at body 1683's entry (AFTER
the locals header — 1683 has 20 locals, 2 groups) and appends a dump fn
(type (i32)->(), frame 352) that writes:

  [f+16 .. f+111]   96 raw bytes at args_ptr        (the 5 entry pairs)
  [f+112.. f+271]   32 bytes at each S_t = [args+16t+8]  (t=0..4, shape structs)
  [f+272.. f+303]   32 bytes at [args+20]           (the X struct)
  iov @ f+304 (len 288), nwritten @ f+312

Usage: patch-descdump.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".descdump"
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


# --- 1. section walk ---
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

new_type = None
for ti, (params, results) in enumerate(types):
    if params == [0x7F] and results == []:
        new_type = ti
        break
assert new_type is not None, "no (i32)->() type found"
print(f"appended-fn typeidx = {new_type}")

fn_cnt, _ = uleb(data, fn_payload)
code_cnt, _ = uleb(data, code_payload)
assert fn_cnt == code_cnt
new_fn = import_count + fn_cnt
print(f"import_count={import_count} fn count={fn_cnt} -> new function index = {new_fn}")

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
assert body_start is not None
print(f"body {BODY_DEF}: size LEB at 0x{size_leb_pos:x}, code 0x{body_start:x}..0x{body_end:x}")
ng, p = uleb(data, body_start)
hdr = p - body_start
for g in range(ng):
    nc, p = uleb(data, p)
    p += 1  # valtype byte
hdr_len = p - body_start
print(f"locals groups: {ng}, header {hdr_len} bytes (first byte 0x{data[body_start]:02x})")
code_start = body_start + hdr_len

# --- 3. build the appended dump body ---
# (i32)->(): a = local 0; locals: f=1, iov=2, s=3. Frame 352 (0x160).
body = bytearray.fromhex("01 03 7f")
# f = sp - 352 ; sp = f
body += bytearray.fromhex("23 00 41 e0 02 6b 22 01 24 00")


def s32(dst_off, src_ptr, src_off):
    """[f+dst_off] = [src_ptr + src_off]  (both i32)"""
    return bytearray.fromhex(
        "20 01 41 %s 6a 20 00 41 %s 6a 28 02 00 36 02 00" %
        (leb(dst_off), leb(src_off)))


def leb(v):
    return " ".join("%02x" % b for b in uleb_enc(v))


# payload A: 96 raw bytes at args_ptr (24 x i32)
for i in range(24):
    body += s32(16 + 4 * i, 0, 4 * i)
# payload B: per-tensor struct S_t = [args+16t+8], 32 bytes each (t=0..4)
for t in range(5):
    src_off = 8 + 16 * t
    dst = 112 + 32 * t
    # s = [args + src_off]
    body += bytearray.fromhex("20 00 41 %s 6a 28 02 00 21 03" % leb(src_off))
    for i in range(8):
        body += bytearray.fromhex("20 01 41 %s 6a 20 03 41 %s 6a 28 02 00 36 02 00" %
                                  (leb(dst + 4 * i), leb(4 * i)))
# payload C: 32 bytes at [args+20] (the X struct)
body += bytearray.fromhex("20 00 41 14 6a 28 02 00 21 03")
for i in range(8):
    body += bytearray.fromhex("20 01 41 %s 6a 20 03 41 %s 6a 28 02 00 36 02 00" %
                              (leb(272 + 4 * i), leb(4 * i)))
# iov at f+304: [iov+0] = f+16, [iov+4] = 288
body += bytearray.fromhex("20 01 41 %s 6a 21 02" % leb(304))
body += bytearray.fromhex("20 02 20 01 41 10 6a 36 02 00")
body += bytearray.fromhex("20 02 41 %s 36 02 04" % leb(288))
# fd_write(2, iov, 1, nwritten@f+312); drop
body += bytearray.fromhex("41 02 20 02 41 01 20 01 41 %s 6a 10 05 1a" % leb(312))
# sp = f + 352
body += bytearray.fromhex("20 01 41 e0 02 6a 24 00")
body.append(0x0B)
print(f"dump body: {len(body)} bytes")

# --- 4. splice `local.get 1 / call new_fn` into body 1683 ---
call_seq = b"\x20\x01" + b"\x10" + uleb_enc(new_fn)
old_code = bytes(data[code_start:body_end])
new_code = old_code[:0] + call_seq + old_code  # locals header stays FIRST
old_len = body_end - size_leb_pos
new_len = len(uleb_enc(len(new_code) + hdr_len)) + hdr_len + len(new_code)
delta = new_len - old_len
print(f"body splice: {len(call_seq)}B call at 0x{code_start:x}, delta {delta}")
data[size_leb_pos:body_end] = uleb_enc(hdr_len + len(new_code)) + \
    bytes(data[body_start : body_start + hdr_len]) + new_code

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
code_end = code_payload + code_size + delta
data[code_end:code_end] = uleb_enc(len(body)) + body
cleb_pos, cleb_end = code_size_leb_pos
code_delta = delta + (len(uleb_enc(code_cnt + 1)) - len(uleb_enc(code_cnt))) \
    + len(uleb_enc(len(body))) + len(body)
data[cleb_pos:cleb_end] = uleb_enc(code_size + code_delta)

open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
