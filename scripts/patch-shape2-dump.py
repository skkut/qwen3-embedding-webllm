#!/usr/bin/env python3
"""DIAGNOSTIC patch: dump the shape_func2 invoker's argument descriptor.

body 1808 (module func 1819 = the invoker for Relax shape function
shape_func2) receives (closure=0, args_ptr=1, count=2, ret_ptr=3) and
validates a single NDArray-like descriptor at args_ptr before computing
the output shape. It returns 127 on validation failure, which the guard
in body 1288 turns into ThrowError{185472, ""} — i.e. we see NO message.

This patch injects a dump at body 1808's entry:
  64 raw bytes at args_ptr              (the full descriptor + overrun)
  32 raw bytes at *(args_ptr+20)        (the shape vector, 4 x i64)

via fd_write(2, ...) before the original code runs.

Usage: patch-shape2-dump.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".shape2dump"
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


# --- 1. section walk: find code section ---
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

# --- 2. locate body 1808 (track the SIZE LEB start, not just p-after) ---
p = code_payload
cnt, p = uleb(data, p)
size_leb_pos = body_start = body_end = None
for bi in range(cnt):
    size_leb_pos = p
    bs, p = uleb(data, p)
    if bi == 1808:
        body_start = p  # code start (locals header)
        body_end = p + bs
        break
    p += bs
assert body_start is not None
print(f"body 1808: size LEB at 0x{size_leb_pos:x}, code 0x{body_start:x}"
      f"..0x{body_end:x} (size 0x{body_end - body_start:x})")

# locals header right after the body-size LEB: expect 1 byte (0 groups -> `00`)
ng, p = uleb(data, body_start)
print(f"locals groups: {ng} (at file 0x{p:x})")
assert ng == 0, f"expected 0 locals groups, got {ng}"

# --- 3. build the dump body ---
# locals: 1 group, 3 x i32 (frame=4, iov=5, shape_ptr=6)
body = bytearray.fromhex("01 03 7f")
# frame = sp - 108 ; sp = frame
body += bytearray.fromhex("23 00 41 6c 6b 22 04 24 00")

# 16 x i32: [f+4i] = [a+4i]  (a = local 1)
for i in range(16):
    body += bytes.fromhex("20 04 20 01")
    if i:
        body += bytes.fromhex("41 %02x 6a" % (4 * i))
    body += bytes.fromhex("28 02 00 36 02 %02x" % (4 * i))

# shape_ptr = [a+20] -> local 6 ; 4 x i64: [f+64+8i] = [s+8i]
# NOTE: i64.load = 0x29 (NOT 0x28 = i32.load!); local.set = 0x21 (NOT
# 0x22 tee — tee leaves a stack copy that pollutes the fallthru!)
body += bytes.fromhex("20 01 41 14 6a 21 06")
for i in range(4):
    body += bytes.fromhex("20 04 41 %02x 6a 20 06 29 03 %02x 37 03 00"
                          % (64 + 8 * i, 8 * i))

# iov at f+96 : [iov+0]=frame, [iov+4]=96
body += bytes.fromhex("20 04 41 60 6a 21 05")
body += bytes.fromhex("20 05 20 04 36 02 00")
body += bytes.fromhex("20 05 41 60 36 02 04")
# fd_write(2, iov, 1, iov+8); drop
body += bytes.fromhex("41 02 20 05 41 01 20 05 41 08 6a 10 05 1a")
# sp = f + 108
body += bytes.fromhex("20 04 41 6c 6a 24 00")
print(f"dump body: {len(body)} bytes")

# --- 4. splice: replace [size LEB .. body end], grow section ---
# NOTE: `p` is already PAST the original 1-byte locals header (`00`), so
# old_body is the original CODE only; the dump body carries the new
# locals header (`01 03 7f`) itself.
old_body = bytes(data[p : body_end])
new_body = bytes(body) + old_body
assert len(body) + (body_end - p) == len(new_body)
old_len = body_end - size_leb_pos  # old body INCLUDING its size LEB
new_len = len(uleb_enc(len(new_body))) + len(new_body)
delta = new_len - old_len
print(f"old body total {old_len}, new body total {new_len}, delta {delta}")

data[size_leb_pos:body_end] = uleb_enc(len(new_body)) + new_body

# patch code section size
cl_leb_pos, cl_leb_end = code_size_leb_pos
data[cl_leb_pos:cl_leb_end] = uleb_enc(code_size + delta)
# note: section-size LEB and body-size LEB may shift bytes; the re-walk
# above is safe because nothing else references bodies by offset.

open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
