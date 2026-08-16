#!/usr/bin/env python3
"""Find WGSL kernels in a compiled wasm that bind the SAME storage buffer with
conflicting access modes (read vs read_write) in one dispatch.

WebGPU validation rejects such dispatches:
  "[Buffer] usage (Storage(read-write)|Storage(read-only)) includes writable
   usage and another usage in the same synchronization scope."

TVM's webgpu codegen produces this when an in-place TIR kernel is emitted with
the buffer appearing as both an input param (read) and an output param
(read_write) with distinct bindings.

Usage: find-dual-usage.py <model.wasm>
"""
import re
import sys
from pathlib import Path


def iter_wgsl_strings(data: bytes):
    """Yield WGSL shader texts embedded in the wasm binary (string literals)."""
    # crude but effective: walk printable runs; shaders start with the
    # "//---...\n// Function:" banner and contain "@group(0) @binding("
    for m in re.finditer(rb"//[-=]+\n// Function: ([A-Za-z0-9_]+)", data):
        start = m.start()
        name = m.group(1).decode()
        # shader body ends at the next NUL or a long non-printable stretch
        end = data.find(b"\x00", start)
        if end < 0:
            end = start + 200000
        yield name, data[start:end]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    data = Path(argv[1]).read_bytes()
    bind_re = re.compile(
        rb"@group\(0\) @binding\((\d+)\) var<storage, (read|read_write)> (\w+) :"
    )
    found = False
    for name, body in iter_wgsl_strings(data):
        bindings = [(int(n), m.decode(), v.decode())
                    for n, m, v in bind_re.findall(body)]
        by_var = {}
        for binding, mode, var in bindings:
            by_var.setdefault(var, []).append((binding, mode))
        for var, bs in by_var.items():
            modes = {b[1] for b in bs}
            if len(modes) > 1:
                found = True
                print(f"KERNEL {name}: buffer '{var}' bound multiple ways: {sorted(bs)}")
                print(f"  full bindings: {sorted(bindings)}")
    if not found:
        print("no dual-usage (read + read_write) binding found in any WGSL kernel")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
