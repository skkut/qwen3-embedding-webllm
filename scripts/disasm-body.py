#!/usr/bin/env python3
"""Full instruction disassembler for one wasm body, with block-structure
indentation and LEB const/call decoding. Usage: disasm-body.py <in.wasm> <body_idx>"""
import sys

path = sys.argv[1]
data = open(path, "rb").read()
assert data[:4] == b"\x00asm"
BI = int(sys.argv[2])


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


def sleb(d, p):
    v = 0
    sh = 0
    while True:
        b = d[p]
        p += 1
        v |= (b & 0x7F) << sh
        sh += 7
        if not (b & 0x80):
            if sh < 32 and (b & 0x40):
                v |= -(1 << sh)
            return v, p


# --- imports + code section ---
pos = 8
ic = 0
co = None
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, pos = uleb(data, pos)
    if sid == 2:
        cnt, p = uleb(data, pos)
        for _ in range(cnt):
            ln, p = uleb(data, p); p += ln
            ln, p = uleb(data, p); p += ln
            k = data[p]; p += 1
            if k == 0:
                ic += 1; _, p = uleb(data, p)
            elif k == 1:
                p += 1; f = data[p]; p += 1; p += 4
                if f & 1: p += 4
            elif k == 2:
                f = data[p]; p += 1; p += 4
                if f & 1: p += 4
            elif k == 3:
                p += 2
    elif sid == 10:
        co = pos
        break
    pos += size

cnt, p = uleb(data, co)
bodies = []
for _ in range(cnt):
    bs, p = uleb(data, p)
    bodies.append((p, bs))
    p += bs

s, sz = bodies[BI]
b = data[s : s + sz]
print(f"body {BI} = module func {BI + ic}: file 0x{s:x} size 0x{sz:x}\n")

# skip locals declaration
n, p = uleb(b, 0)
for _ in range(n):
    c, p = uleb(b, p)
    p += 1  # valtype
print(f"(locals header: {p} bytes)")
i = p

# one-byte opcodes; (name, has_extra)
OPS = {
    0x00: "unreachable", 0x01: "nop", 0x02: ("block", 1), 0x03: ("loop", 1),
    0x04: ("if", 1), 0x05: "else", 0x0b: "end", 0x0c: ("br", 1), 0x0d: ("br_if", 1),
    0x0e: ("br_table", -1), 0x0f: "return", 0x10: ("call", 1), 0x11: ("call_indirect", -1),
    0x12: ("return_call", 1), 0x13: ("return_call_indirect", -1),
    0x1a: "drop", 0x1b: "select", 0x1c: ("select_t", -1),
    0x20: ("local.get", 1), 0x21: ("local.set", 1), 0x22: ("local.tee", 1),
    0x23: ("global.get", 1), 0x24: ("global.set", 1),
    0x25: ("table.get", 1), 0x26: ("table.set", 1),
    0x28: ("i32.load", 2), 0x29: ("i64.load", 2), 0x2a: ("f32.load", 2),
    0x2b: ("f64.load", 2), 0x2c: ("i32.load8_s", 2), 0x2d: ("i32.load8_u", 2),
    0x2e: ("i32.load16_s", 2), 0x2f: ("i32.load16_u", 2), 0x30: ("i64.load8_s", 2),
    0x31: ("i64.load8_u", 2), 0x32: ("i64.load16_s", 2), 0x33: ("i64.load16_u", 2),
    0x34: ("i64.load32_s", 2), 0x35: ("i64.load32_u", 2),
    0x36: ("i32.store", 2), 0x37: ("i64.store", 2), 0x38: ("f32.store", 2),
    0x39: ("f64.store", 2), 0x3a: ("i32.store8", 2), 0x3b: ("i32.store16", 2),
    0x3c: ("i64.store8", 2), 0x3d: ("i64.store16", 2), 0x3e: ("i64.store32", 2),
    0x3f: ("memory.size", 1), 0x40: ("memory.grow", 1),
    0x41: ("i32.const", 1), 0x42: ("i64.const", 1), 0x43: ("f32.const", 4),
    0x44: ("f64.const", 8), 0x45: "i32.eqz", 0x46: "i32.eq", 0x47: "i32.ne",
    0x48: "i32.lt_s", 0x49: "i32.lt_u", 0x4a: "i32.gt_s", 0x4b: "i32.gt_u",
    0x4c: "i32.le_s", 0x4d: "i32.le_u", 0x4e: "i32.ge_s", 0x4f: "i32.ge_u",
    0x50: "i64.eqz", 0x51: "i64.eq", 0x52: "i64.ne", 0x53: "i64.lt_s",
    0x54: "i64.lt_u", 0x55: "i64.gt_s", 0x56: "i64.gt_u", 0x57: "i64.le_s",
    0x58: "i64.le_u", 0x59: "i64.ge_s", 0x5a: "i64.ge_u",
    0x5b: "f32.eq", 0x5c: "f32.ne", 0x5d: "f32.lt", 0x5e: "f32.gt",
    0x5f: "f32.le", 0x60: "f32.ge", 0x61: "f64.eq", 0x62: "f64.ne",
    0x63: "f64.lt", 0x64: "f64.gt", 0x65: "f64.le", 0x66: "f64.ge",
    0x67: "i32.clz", 0x68: "i32.ctz", 0x69: "i32.popcnt", 0x6a: "i32.add",
    0x6b: "i32.sub", 0x6c: "i32.mul", 0x6d: "i32.div_s", 0x6e: "i32.div_u",
    0x6f: "i32.rem_s", 0x70: "i32.rem_u", 0x71: "i32.and", 0x72: "i32.or",
    0x73: "i32.xor", 0x74: "i32.shl", 0x75: "i32.shr_s", 0x76: "i32.shr_u",
    0x77: "i32.rotl", 0x78: "i32.rotr",
    0x79: "i64.clz", 0x7a: "i64.ctz", 0x7b: "i64.popcnt", 0x7c: "i64.add",
    0x7d: "i64.sub", 0x7e: "i64.mul", 0x7f: "i64.div_s", 0x80: "i64.div_u",
    0x81: "i64.rem_s", 0x82: "i64.rem_u", 0x83: "i64.and", 0x84: "i64.or",
    0x85: "i64.xor", 0x86: "i64.shl", 0x87: "i64.shr_s", 0x88: "i64.shr_u",
    0x89: "i64.rotl", 0x8a: "i64.rotr",
    0x8b: "f32.abs", 0x8c: "f32.neg", 0x8d: "f32.ceil", 0x8e: "f32.floor",
    0x8f: "f32.trunc", 0x90: "f32.nearest", 0x91: "f32.sqrt", 0x92: "f32.add",
    0x93: "f32.sub", 0x94: "f32.mul", 0x95: "f32.div", 0x96: "f32.min",
    0x97: "f32.max", 0x98: "f32.copysign",
    0x99: "f64.abs", 0x9a: "f64.neg", 0x9b: "f64.ceil", 0x9c: "f64.floor",
    0x9d: "f64.trunc", 0x9e: "f64.nearest", 0x9f: "f64.sqrt", 0xa0: "f64.add",
    0xa1: "f64.sub", 0xa2: "f64.mul", 0xa3: "f64.div", 0xa4: "f64.min",
    0xa5: "f64.max", 0xa6: "f64.copysign",
    0xa7: "i32.wrap_i64", 0xa8: "i32.trunc_f32_s", 0xa9: "i32.trunc_f32_u",
    0xaa: "i32.trunc_f64_s", 0xab: "i32.trunc_f64_u",
    0xac: "i64.extend_i32_s", 0xad: "i64.extend_i32_u",
    0xae: "i64.trunc_f32_s", 0xaf: "i64.trunc_f32_u",
    0xb0: "i64.trunc_f64_s", 0xb1: "i64.trunc_f64_u",
    0xb2: "f32.convert_i32_s", 0xb3: "f32.convert_i32_u",
    0xb4: "f32.convert_i64_s", 0xb5: "f32.convert_i64_u",
    0xb6: "f32.demote_f64", 0xb7: "f64.convert_i32_s", 0xb8: "f64.convert_i32_u",
    0xb9: "f64.convert_i64_s", 0xba: "f64.convert_i64_u",
    0xbb: "f64.promote_f32", 0xbc: "i32.reinterpret_f32",
    0xbd: "i64.reinterpret_f64", 0xbe: "f32.reinterpret_i32",
    0xbf: "f64.reinterpret_i64",
    0xc0: ("i32.extend8_s", 0), 0xc1: ("i32.extend16_s", 0),
    0xc2: ("i64.extend8_s", 0), 0xc3: ("i64.extend16_s", 0), 0xc4: ("i64.extend32_s", 0),
    0xd0: ("ref.null", 1), 0xd1: "ref.is_null", 0xd2: ("ref.func", 1),
}

# 0xfc-prefixed sub-opcodes: (name, immediate kind)
#  0 = none, 1 = one uleb, 2 = two ulebs
FC_OPS = {
    0x00: ("i32.trunc_sat_f32_s", 0), 0x01: ("i32.trunc_sat_f32_u", 0),
    0x02: ("i32.trunc_sat_f64_s", 0), 0x03: ("i32.trunc_sat_f64_u", 0),
    0x04: ("i64.trunc_sat_f32_s", 0), 0x05: ("i64.trunc_sat_f32_u", 0),
    0x06: ("i64.trunc_sat_f64_s", 0), 0x07: ("i64.trunc_sat_f64_u", 0),
    0x08: ("memory.init", 2), 0x09: ("data.drop", 1),
    0x0a: ("memory.copy", 2), 0x0b: ("memory.fill", 1),
    0x0c: ("table.init", 2), 0x0d: ("elem.drop", 1),
    0x0e: ("table.copy", 2), 0x0f: ("table.grow", 1),
    0x10: ("table.size", 1), 0x11: ("table.fill", 1),
}
# 0xfd SIMD: sub-opcodes that carry align+offset or lane immediates
FD_LOAD = set(range(0x00, 0x0c)) | {0x5c, 0x5d}     # v128.load .. v128.store, load32/64_zero
FD_LANE = set(range(0x15, 0x1d)) | set(range(0x1d, 0x25))  # extract/replace lanes: 1 lane byte
FD_LANE_LOAD = set(range(0x5e, 0x66))               # load/store lane: lane + align + offset

depth = 0
while i < len(b):
    op = b[i]
    if op in (0xfc, 0xfd, 0xfe):
        sub, n = uleb(b, i + 1)
        args = []
        if op == 0xfc:
            name, kind = FC_OPS.get(sub, (f"fc_{sub:#x}", 0))
            if kind == 1:
                v, n = uleb(b, n)
                args = [str(v)]
            elif kind == 2:
                v, n = uleb(b, n)
                w, n = uleb(b, n)
                args = [str(v), str(w)]
        elif op == 0xfd:
            import struct
            if sub == 0x0c or sub == 0x0d:  # v128.const / i8x16.shuffle: 16 raw bytes
                name = "v128.const" if sub == 0x0c else "i8x16.shuffle"
                args = [b[n : n + 16].hex()]
                n += 16
            elif sub in FD_LANE_LOAD:  # lane + align + offset
                name = f"fd_{sub:#x}"
                lv, n = uleb(b, n)
                a, n = uleb(b, n)
                o, n = uleb(b, n)
                args = [f"lane={lv} align={a} off={o}"]
            elif sub in FD_LANE:
                name = f"fd_{sub:#x}"
                lv, n = uleb(b, n)
                args = [f"lane={lv}"]
            elif sub in FD_LOAD:
                name = f"fd_{sub:#x}"
                a, n = uleb(b, n)
                o, n = uleb(b, n)
                args = [f"align={a} off={o}"]
            else:
                name = f"fd_{sub:#x}"
        else:  # 0xfe atomics
            if sub == 0x03:  # atomic.fence
                name = "atomic.fence"
            elif 0x00 <= sub <= 0x02 or 0x04 <= sub <= 0x1e:  # memory ops: align+offset
                name = f"fe_{sub:#x}"
                a, n = uleb(b, n)
                o, n = uleb(b, n)
                args = [f"align={a} off={o}"]
            else:
                name = f"fe_{sub:#x}"
        print(f"  +{i:04x}: {'  ' * depth}{name} {' '.join(args)}".rstrip())
        i = n
        continue
    if op in OPS:
        spec = OPS[op]
        if spec == -1:
            print(f"  +{i:04x}: {'  ' * depth}OP 0x{op:02x} (prefix)")
            i += 1
            continue
        if isinstance(spec, tuple):
            name, extra = spec
        else:
            name, extra = spec, 0
        args = []
        n = i + 1
        if op in (0x02, 0x03, 0x04):
            bt, n = uleb(b, n)
            args.append(f"bt={bt}")
        elif op == 0x0e:  # br_table: vec of labels + default
            lcnt, n = uleb(b, n)
            for _ in range(lcnt):
                v, n = uleb(b, n)
                args.append(str(v))
            v, n = uleb(b, n)
            args.append(f"default {v}")
        elif op == 0x11 or op == 0x13:  # call_indirect
            t, n = uleb(b, n)
            tb, n = uleb(b, n)
            args = [f"type={t} table={tb}"]
        elif op == 0x1c:  # select_t
            lc, n = uleb(b, n)
            for _ in range(lc):
                t, n = uleb(b, n)
                args.append(str(t))
        elif op == 0x3f or op == 0x40:  # memory.size / memory.grow
            mi, n = uleb(b, n)
            args = [str(mi)]
        elif op in (0x41, 0x42):
            v, n = uleb(b, n)
            if op == 0x41:
                v = v if v < (1 << 31) else v - (1 << 32)
                args = [str(v)]
            else:
                v, n = sleb(b, i + 1)
                args = [f"{v} (0x{v & 0xFFFFFFFFFFFFFFFF:x})"]
        elif op == 0x43:  # f32.const
            import struct
            f = struct.unpack("<f", b[n : n + 4])[0]
            n += 4
            args = [f"{f!r}"]
        elif op == 0x44:  # f64.const
            import struct
            f = struct.unpack("<d", b[n : n + 8])[0]
            n += 8
            args = [f"{f!r}"]
        elif op == 0xd0:  # ref.null
            args = [f"heap=0x{uleb(b, n)[0]:x}"]
            n = uleb(b, n)[1]
        elif extra == 1:
            v, n = uleb(b, n)
            args = [str(v)]
        elif extra == 2:
            a, n = uleb(b, n)
            o, n = uleb(b, n)
            args = [f"align={a} offset={o}"]
        if op == 0x04:
            print(f"  +{i:04x}: {'  ' * depth}if ({' '.join(args)})")
            depth += 1
            i = n
            continue
        if op == 0x05:
            print(f"  +{i:04x}: {'  ' * depth}else")
            i = n
            continue
        if op == 0x0b:
            depth = max(0, depth - 1)
            print(f"  +{i:04x}: {'  ' * depth}end")
            i = n
            continue
        print(f"  +{i:04x}: {'  ' * depth}{name} {' '.join(args)}".rstrip())
        i = n
    else:
        print(f"  +{i:04x}: {'  ' * depth}?? 0x{op:02x} (unknown)")
        i += 1
