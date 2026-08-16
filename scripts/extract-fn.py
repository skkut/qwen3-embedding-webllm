#!/usr/bin/env python3
"""Extract and mini-disassemble one function body from a wasm.

Finds the DEFINED body for a module function index (fn_idx = import_count +
defined index). Prints the body hex, then a targeted disassembly that
resolves every `call` target (so we can see which function throws and with
what error code).

Usage: extract-fn.py <in.wasm> <fn_idx> [opcode-hints]
"""
import sys

data = open(sys.argv[1], "rb").read()
fn_idx = int(sys.argv[2])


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


# --- section walk ---
pos = 8
import_count = 0
code_payload = code_size = None
types = []
while pos < len(data):
    sid = data[pos]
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
        cnt, p = uleb(data, payload)
        fn_types = list(data[p : p + cnt])
    elif sid == 10:
        code_payload, code_size = payload, size
        break
    pos = payload + size

print(f"imports={import_count}  types: {len(types)}")

# find the defined index
defined_idx = fn_idx - import_count
if defined_idx < 0:
    raise SystemExit(f"fn_idx {fn_idx} is an import")
print(f"fn {fn_idx} = defined body #{defined_idx}, typeidx {fn_types[defined_idx]}")
t = types[fn_types[defined_idx]]
print(f"type: params={[hex(x) for x in t[0]]} results={[hex(x) for x in t[1]]}")

# walk bodies to find it
p = code_payload
cnt, p = uleb(data, p)
for bi in range(cnt):
    size_leb_pos = p
    bs, p = uleb(data, p)
    if bi == defined_idx:
        body_start = p
        body_end = p + bs
        break
    p += bs
print(f"body {defined_idx}: {bs} bytes at file 0x{body_start:x}..0x{body_end:x}")

# locals
ng, q = uleb(data, body_start)
nlocals = 0
decl = []
for g in range(ng):
    nc, q = uleb(data, q)
    vt = data[q]
    q += 1
    decl.append((nc, vt))
    nlocals += nc
print(f"locals groups: {decl} ({nlocals} locals) -> params+locals total {t[0].__len__() + nlocals}")
code_start = q

VT = {0x7F: "i32", 0x7E: "i64", 0x7D: "f32", 0x7C: "f64", 0x7B: "v128"}
LEB_OPS = {0x41, 0x42, 0x44, 0x43, 0x40 + 0x00}  # const ops (i32/i64/f64/f32)
# simple decoder: opcode -> operand consumption
ONE_BYTE = {0x41: 1, 0x42: 2, 0x44: 2, 0x43: 2}  # const i32/i64/f64/f32 (i64/f64 = s33/s32 LEB, treat as 2 max)
BLOCKS = {0x02, 0x03, 0x04}
NAME = {
    0x02: "block", 0x03: "loop", 0x04: "if", 0x05: "else", 0x0B: "end",
    0x20: "local.get", 0x21: "local.set", 0x22: "local.tee",
    0x23: "global.get", 0x24: "global.set", 0x10: "call", 0x11: "call_indirect",
    0x41: "i32.const", 0x42: "i64.const", 0x28: "i32.load", 0x29: "i64.load",
    0x2A: "f32.load", 0x2B: "f64.load", 0x36: "i32.store", 0x37: "i64.store",
    0x3A: "i32.store8", 0x3B: "i32.store16", 0x3E: "i64.store8", 0x3F: "i64.store16",
    0x40: "i64.store32", 0x1A: "drop", 0x1B: "select", 0x0C: "br", 0x0D: "br_if",
    0x45: "i32.eqz", 0x46: "i32.eq", 0x47: "i32.ne", 0x48: "i32.lt_s", 0x49: "i32.lt_u",
    0x4A: "i32.gt_s", 0x4B: "i32.gt_u", 0x4C: "i32.le_s", 0x4D: "i32.le_u",
    0x4E: "i32.ge_s", 0x4F: "i32.ge_u", 0x50: "i64.eqz", 0x51: "i64.eq", 0x52: "i64.ne",
    0x53: "i64.lt_s", 0x54: "i64.lt_u", 0x55: "i64.gt_s", 0x56: "i64.gt_u",
    0x57: "i64.le_s", 0x58: "i64.le_u", 0x59: "i64.ge_s", 0x5A: "i64.ge_u",
    0x6A: "i32.add", 0x6B: "i32.sub", 0x6C: "i32.mul", 0x6D: "i32.div_s",
    0x6E: "i32.div_u", 0x6F: "i32.rem_s", 0x70: "i32.rem_u", 0x71: "i32.and",
    0x72: "i32.or", 0x73: "i32.xor", 0x74: "i32.shl", 0x75: "i32.shr_s",
    0x76: "i32.shr_u", 0x77: "i32.rotl", 0x78: "i32.rotr", 0x7C: "i64.add",
    0x7D: "i64.sub", 0x7E: "i64.mul", 0x7F: "i64.div_s", 0x80: "i64.div_u",
    0x81: "i64.rem_s", 0x82: "i64.rem_u", 0x83: "i64.and", 0x84: "i64.or",
    0x85: "i64.xor", 0x86: "i64.shl", 0x87: "i64.shr_s", 0x88: "i64.shr_u",
    0x89: "i64.rotl", 0x8A: "i64.rotr", 0x8B: "i32.wrap_i64", 0xA7: "i32.extend8_s",
    0xC0: "i32.trunc_f64_s", 0xC4: "i64.trunc_f64_s", 0xD2: "f64.convert_i64_s",
}

q = code_start
instrs = []
while q < body_end:
    op = data[q]
    here = q
    q += 1
    name = NAME.get(op, f"op{op:02x}")
    if op in (0x02, 0x03, 0x04):  # block/loop/if: blocktype
        bt = data[q]
        q += 1
        name += f" [{hex(bt)}]"
    elif op in (0x20, 0x21, 0x22, 0x23, 0x24, 0x0C, 0x0D):  # local/global/br idx
        v, q = uleb(data, q)
        name += f" {v}"
    elif op == 0x10:  # call
        v, q = uleb(data, q)
        name += f" ->fn{v}"
    elif op == 0x11:  # call_indirect
        v, q = uleb(data, q)
        tbl = data[q]
        q += 1
        name += f" type{v} tbl{tbl}"
    elif op in (0x28, 0x29, 0x2A, 0x2B, 0x36, 0x37, 0x3A, 0x3B, 0x3E, 0x3F, 0x40):
        al = data[q]
        q += 1
        off, q = uleb(data, q)
        name += f" a={al} o={off}"
    elif op == 0x41:  # i32.const (sleb)
        v, q = uleb(data, q)
        if v & 0x40:
            v |= ~0x7F
        name += f" {v}"
    elif op == 0x42:  # i64.const (sleb)
        v, q = uleb(data, q)
        if v & 0x40:
            v |= ~0x7F
        name += f" {v}"
    elif op == 0x43:  # f32.const
        q += 4
    elif op == 0x44:  # f64.const
        q += 8
    instrs.append((here, name))

for here, name in instrs:
    print(f"  0x{here - body_start:04x}: {name}")
