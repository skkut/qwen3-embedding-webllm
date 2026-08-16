#!/usr/bin/env python3
"""Definitive check of the registration→shim alignment.

For each kernel registration (pool offset, idx):
  - pool offset → kernel name (from the data segments)
  - export section: name → function index  (the shim JS calls directly)
  - elem segment: position → function index (what table dispatch lands on)
Check elem[reg_idx] == export(name) (baseline) and elem[reg_idx+1] (patched).
"""
import sys


def read_leb(b, i):
    r = 0
    s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        if not (x & 0x80):
            return r, i
        s += 7


def read_name(b, i):
    n, i = read_leb(b, i)
    return b[i:i + n].decode("utf-8", "replace"), i + n


def sections(b):
    i = 8
    out = {}
    while i < len(b):
        sid = b[i]
        i += 1
        size, i = read_leb(b, i)
        out.setdefault(sid, []).append((i, i + size))
        i += size
    return out


def parse_exports(b):
    """id 7: vec of (name, kind, index)"""
    secs = sections(b)[7]
    out = {}
    for start, end in secs:
        i = start
        n, i = read_leb(b, i)
        for _ in range(n):
            name, i = read_name(b, i)
            kind = b[i]
            idx, i = read_leb(b, i + 1)
            if kind == 0:  # func
                out[name] = idx
    return out


def parse_data(b):
    """id 11: vec of segments (flags, offset expr, bytes) -> {mem_off: bytes}"""
    secs = sections(b)[11]
    segs = []
    for start, end in secs:
        i = start
        n, i = read_leb(b, i)
        for _ in range(n):
            flags = b[i]
            i += 1
            off = None
            if flags == 0:
                assert b[i] == 0x41, "expected i32.const"
                off, i = read_leb(b, i + 1)
                assert b[i] == 0x0B
                i += 1
            else:
                raise SystemExit(f"unsupported data flags {flags}")
            size, i = read_leb(b, i)
            segs.append((off, b[i:i + size]))
            i += size
    return segs


def parse_elem(b):
    """id 9: the toolchain's layout — flags, i32.const off, end, count, funcidxs"""
    secs = sections(b)[9]
    for start, end in secs:
        i = start
        n, i = read_leb(b, i)
        if n != 1:
            raise SystemExit(f"elem segment count {n} != 1")
        flags = b[i]
        i += 1
        assert b[i] == 0x41, "expected i32.const offset expr"
        off, i = read_leb(b, i + 1)
        assert b[i] == 0x0B
        i += 1
        cnt, i = read_leb(b, i)
        entries = []
        for _ in range(cnt):
            f, i = read_leb(b, i)
            entries.append(f)
        return off, entries
    raise SystemExit("no elem section")


def main():
    wasm = sys.argv[1]
    b = open(wasm, "rb").read()
    exports = parse_exports(b)
    segs = parse_data(b)
    elem_off, elem = parse_elem(b)
    print(f"elem offset {elem_off}, {len(elem)} entries; {len(exports)} exports")

    def name_at(off):
        for so, seg in segs:
            if so <= off < so + len(seg):
                end = seg.find(b"\x00", off - so)
                if end == -1:
                    end = len(seg)
                return seg[off - so:end].decode("utf-8", "replace")
        return None

    # registration sites: (pool, idx) — reuse the same scan as the patch script
    code_off = code_end = None
    i = 8
    while i < len(b):
        sid = b[i]
        i += 1
        size, i = read_leb(b, i)
        if sid == 10:
            code_off = i - 1
            code_end = i + size
            break
        i += size
    regs = []
    i = code_off
    while i < code_end - 5:
        if b[i] == 0x41:
            po, j = read_leb(b, i + 1)
            if b[j] == 0x41:
                idx, k = read_leb(b, j + 1)
                if b[k] == 0x10 and b[k + 1] == 0xC2 and b[k + 2] == 0x02 and b[k + 3] in (0x1A, 0x36):
                    regs.append((po, idx))
                    i = k + 4
                    continue
        i += 1

    print(f"{len(regs)} registration sites")
    bad = 0
    for po, idx in regs:
        nm = name_at(po)
        if nm is None:
            print(f"  pool {po} idx {idx}: no data segment")
            continue
        if not nm.startswith("__tvm_ffi_"):
            print(f"  pool {po} idx {idx}: non-kernel name {nm!r}")
            continue
        exp_f = exports.get(nm)
        elem_cur = elem[idx] if 0 <= idx < len(elem) else None
        elem_next = elem[idx + 1] if 0 <= idx + 1 < len(elem) else None
        mark_cur = "OK " if exp_f == elem_cur else "XX "
        mark_next = "OK " if exp_f == elem_next else "   "
        if exp_f != elem_next:
            bad += 1
        print(f"  {nm} idx={idx} export={exp_f} elem[idx]={elem_cur} {mark_cur} elem[idx+1]={elem_next} {mark_next}")
    print(f"mismatches against elem[idx+1]: {bad}")


main()
