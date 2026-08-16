#!/usr/bin/env python3
"""Verify a compiled model wasm before deployment:
   1. No debug-log strings (BOTH instrumentation families: tvm-ffi
      library_module.cc [LM-CALL], and tvm vm.cc/executable.cc
      [VM-CALL]/[VM-INVOKE]/[EXEC] — see rebuild-clean.sh)
   2. No GetCustomAllocator import (tvm-ffi pin drift, landmine 7)
   3. Embedded metadata: context_window_size / prefill_chunk_size /
      max_batch_size at the expected values

Usage: python verify-wasm-meta.py <wasm> --ctx 2048 --batch 8
Exit 0 = all checks pass (prints WASM_META_OK).
"""
import argparse
import re
import sys

DEBUG_STRINGS = [
    b"[LM-CALL]",
    b"[LM-CALL-END]",
    b"[VM-CALL]",
    b"[VM-INVOKE]",
    b"[EXEC] GetFunction",
]
PIN_STRINGS = [b"GetCustomAllocator", b"TVMFFIGetCustomAllocator"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wasm")
    ap.add_argument("--ctx", type=int, required=True)
    ap.add_argument("--batch", type=int, required=True)
    args = ap.parse_args()

    data = open(args.wasm, "rb").read()
    ok = True

    for s in DEBUG_STRINGS:
        n = data.count(s)
        if n:
            print(f"FAIL debug string {s!r}: {n} occurrences")
            ok = False
    if ok:
        print("PASS no debug-log strings (LM-CALL / FDWRITE)")

    for s in PIN_STRINGS:
        if s in data:
            print(f"FAIL pin string {s!r} present (tvm-ffi drifted)")
            ok = False
    if ok:
        print("PASS no GetCustomAllocator strings")

    # Metadata blob: the config JSON embedded in the data section.
    m = re.search(rb'"prefill_chunk_size":\s*(\d+)', data)
    c = re.search(rb'"context_window_size":\s*(\d+)', data)
    b = re.search(rb'"max_batch_size":\s*(\d+)', data)
    for name, found, want in (
        ("prefill_chunk_size", m, args.ctx),
        ("context_window_size", c, args.ctx),
        ("max_batch_size", b, args.batch),
    ):
        got = int(found.group(1)) if found else None
        if got == want:
            print(f"PASS {name} = {got}")
        else:
            print(f"FAIL {name} = {got} (want {want})")
            ok = False

    print(f"wasm size: {len(data)} B")
    print("WASM_META_OK" if ok else "WASM_META_FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
