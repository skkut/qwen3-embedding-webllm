#!/usr/bin/env python3
"""Decode the VM executable (library bin) from the qwen model wasm.

Goal: get the executable's func_table (index -> name) and the bytecode call
indices, to settle where the off-by-2 between graph indices (faddr 2291) and
the kernel table (add_norm_prefill at 2293) originates.

Strategy:
  1. Parse data segments from the wasm binary (not the wat).
  2. Locate the serialized executable: search for magic + the registered
     function names ("fuse_add_norm_prefill", "library_bin", "vmlib").
  3. Dump raw context around each hit for manual inspection.
"""
import struct
import sys

WASM = "/home/ksara/base-orig.wasm"

def read_leb(b, i):
    """unsigned LEB128"""
    r = 0
    s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        if not (x & 0x80):
            return r, i
        s += 7

def parse_data_segments(data):
    segs = []
    i = 0
    n = 0
    while i < len(data):
        flags = data[i]
        i += 1
        if flags & 0x01:
            # passive / shared — no offset
            size, i = read_leb(data, i)
            segs.append((-1, data[i:i+size]))
            i += size
            continue
        if flags & 0x02:
            _, i = read_leb(data, i)  # memidx
        # active: offset expr must be i32.const <n> end
        assert data[i] == 0x41, f"unexpected offset opcode {data[i]:#x} at {i}"
        i += 1
        off, i = read_leb(data, i)
        assert data[i] == 0x0B, "expr must end with 0x0B"
        i += 1
        size, i = read_leb(data, i)
        segs.append((off, data[i:i+size]))
        i += size
        n += 1
    return segs

def find_seg(segs, off):
    for so, seg in segs:
        if so <= off < so + len(seg):
            return so, seg
    return None, None

def dump_ctx(segs, off, n=160):
    so, seg = find_seg(segs, off)
    if seg is None:
        print(f"  off {off}: no segment")
        return
    rel = off - so
    chunk = seg[max(0, rel - 16):rel + n]
    hexs = " ".join(f"{x:02x}" for x in chunk)
    ascii_ = "".join(chr(x) if 32 <= x < 127 else "." for x in chunk)
    print(f"  abs {off} (seg {so}+{rel}):")
    print(f"    hex : {hexs}")
    print(f"    ascii: {ascii_}")

def main():
    b = open(WASM, "rb").read()
    assert b[:8] == b"\x00asm\x01\x00\x00\x00"
    # sections
    i = 8
    sections = []
    while i < len(b):
        sid = b[i]
        i += 1
        size, i = read_leb(b, i)
        sections.append((sid, b[i:i+size]))
        i += size
    data_sections = [s for s in sections if s[0] == 11]
    print(f"sections: {[s[0] for s in sections]}")
    assert len(data_sections) == 1
    segs = parse_data_segments(data_sections[0][1])
    print(f"data segments: {len(segs)}  total bytes: {sum(len(s) for _, s in segs)}")
    print(f"offset range: {min(o for o, _ in segs if o >= 0)} .. {max(o for o, _ in segs)}")

    # search all segments for interesting markers
    markers = [b"vmlib", b"VMLIB", b"library_bin", b"fuse_add_norm_prefill",
               b"fuse_add_norm_decode", b"copy_single_page", b"__tvm_ffi__"]
    for marker in markers:
        hits = []
        for so, seg in segs:
            start = 0
            while True:
                j = seg.find(marker, start)
                if j == -1:
                    break
                hits.append(so + j)
                start = j + 1
        print(f"\n=== {marker.decode(errors='replace')!r}: {len(hits)} hits {hits[:12]}{'...' if len(hits) > 12 else ''}")
        for h in hits[:3]:
            dump_ctx(segs, h, 96)

    # the region the registration pointed at (3077661)
    print("\n=== region 3077500-3077850 ===")
    dump_ctx(segs, 3077500, 350)

    # try to find the executable: often after the __tvm_ffi__library_bin record.
    # dump a broad window around each library_bin hit
    for h in [o for _, o in [(so, so + seg.find(b"library_bin")) for so, seg in segs if seg.find(b"library_bin") != -1]]:
        print(f"\n=== around library_bin at {h} ===")
        dump_ctx(segs, h - 16, 256)

if __name__ == "__main__":
    main()
