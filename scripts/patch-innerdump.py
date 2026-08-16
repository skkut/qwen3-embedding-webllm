#!/usr/bin/env python3
"""DIAGNOSTIC patch: dump the two inner call_indirect dispatches in body 1683
(func 1694, table[2291] — the REAL failing callee).

Each site (pattern `20 01 28 02 18 11 06 00` = local.get 1; i32.load o24;
call_indirect type6) is spliced with tee-saved table index (new local 20)
and result (new local 21), calling the EXISTING dump fn (default 2441,
appended by patch-dispatchdump.py):

  before: (tbl, 0, 0, 0)  -> payload [tbl, 0, mem[0], mem[4], 0, 0]
  after:  (tbl, 0, 0, r)  -> payload [tbl, 0, mem[0], mem[4], 0, result]

Records are distinguishable: the after-record's last field is the result.
Locals header 19x i32 + 1x i64 -> + 2x i32 (adds locals 20, 21).

Usage: patch-innerdump.py <in.wasm> [out.wasm] [dump_fn_index]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".innerdump"
DUMP_FN = int(sys.argv[3], 0) if len(sys.argv) > 3 else 2441
data = bytearray(open(path, "rb").read())
assert data[:4] == b"\x00asm"

BODY_DEF = 1683
OLD = bytes.fromhex("20 01 28 02 18 11 06 00")   # get [spec+24]; call_indirect


def uleb_enc(v):
    o = bytearray()
    while True:
        b = v & 0x7F; v >>= 7
        if v: o.append(b | 0x80)
        else: o.append(b); return bytes(o)
call = b"\x10" + uleb_enc(DUMP_FN)
NEW = (bytes.fromhex("20 01 28 02 18 22 14")       # local.get 1; i32.load o24; tee 20
       + bytes.fromhex("20 14 41 00 41 00 41 00")  # tbl, 0, 0, 0
       + call
       + bytes.fromhex("11 06 00")                 # call_indirect
       + bytes.fromhex("22 15")                    # tee 21 (result)
       + bytes.fromhex("20 14 41 00 41 00 20 15")  # tbl, 0, 0, result
       + call)
NEW = (bytes.fromhex("20 01 28 02 18 22 14")       # local.get 1; i32.load o24; tee 20
       + bytes.fromhex("20 14 41 00 41 00 41 00")  # tbl, 0, 0, 0
       + call
       + bytes.fromhex("11 06 00")                 # call_indirect
       + bytes.fromhex("22 15")                    # tee 21 (result)
       + bytes.fromhex("20 14 41 00 41 00 20 15")  # tbl, 0, 0, result
       + call)
print(f"dump fn = {DUMP_FN}, call bytes = {call.hex()}, splice +{len(NEW)-len(OLD)}B per site")

def uleb(d, p):
    v = 0; sh = 0
    while True:
        b = d[p]; p += 1
        v |= (b & 0x7F) << sh; sh += 7
        if not (b & 0x80): return v, p

# --- locate body 1683 ---
pos = 8
while pos < len(data):
    sid = data[pos]; pos += 1
    size, size_end = uleb(data, pos)
    if sid == 10: break
    pos = size_end + size
code_payload = size_end
p = code_payload
cnt, p = uleb(data, p)
size_leb_pos = body_start = body_end = None
for bi in range(cnt):
    size_leb_pos = p
    bs, p = uleb(data, p)
    if bi == BODY_DEF:
        body_start = p; body_end = p + bs; break
    p += bs
assert body_start is not None
code_start = body_start
print(f"body {BODY_DEF}: code 0x{body_start:x}..0x{body_end:x} ({bs} bytes)")
# measure the locals header generically (ng groups of (count, valtype))
ng, p = uleb(data, body_start)
groups = []
for g in range(ng):
    nc, p = uleb(data, p)
    groups.append((nc, data[p]))
    p += 1
hdr_len = p - body_start
total_locals = sum(nc for nc, _ in groups)
print(f"locals header {hdr_len} B: {groups} = {total_locals} locals")
assert total_locals == 20, f"expected 20 original locals, got {total_locals}"
# append a new group of 2 x i32 (locals 20, 21) and BUMP the group count
# (ng is the FIRST byte — forgetting this parses the new group as an
# instruction, e.g. `02 7f` = block i32, leaving an unclosed block ->
# "function body must end with 'end' opcode" at the body end)
orig_hdr = bytes(data[body_start:p])
hdr = bytes([orig_hdr[0] + 1]) + orig_hdr[1:] + b"\x02\x7f"
code = bytearray(data[body_start + hdr_len:body_end])

# --- splice both sites ---
sites = []
i = 0
while True:
    i = code.find(OLD, i)
    if i < 0: break
    sites.append(i)
    i += 1
print(f"sites found: {len(sites)} (expect 2)")
assert len(sites) == 2
for i in sites[::-1]:
    code[i:i+len(OLD)] = NEW

new_body = hdr + code
old_len = body_end - size_leb_pos
new_len = len(uleb_enc(len(new_body))) + len(new_body)
delta = new_len - old_len
data[size_leb_pos:body_end] = uleb_enc(len(new_body)) + new_body
print(f"body rebuild: delta {delta}")

# --- fix code section size ---
pos = 8
cleb_pos = cleb_end = old_size = None
while pos < len(data):
    sid = data[pos]; sec_start = pos; pos += 1
    size, size_end = uleb(data, pos)
    if sid == 10:
        cleb_pos, cleb_end, old_size = sec_start + 1, size_end, size
        break
    pos = size_end + size
new_size = old_size + delta
data[cleb_pos:cleb_end] = uleb_enc(new_size)

open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
