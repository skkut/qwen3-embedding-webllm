#!/usr/bin/env python3
"""Capture EVERY module that a RunPass invocation throws on. For 1-func modules
(name tir_function) dump the func script + the full unfiltered traceback so the
C++ frames name the pass that calls RenewDefs."""
import sys
import traceback

import tvm
import tvm.ir.transform as it

orig_run = it._ffi_transform_api.RunPass
_CAPTURES = []


def wrap(pass_obj, mod):
    gvs = [str(gv) for gv in mod.get_global_vars()]
    try:
        return orig_run(pass_obj, mod)
    except Exception:
        _CAPTURES.append((str(pass_obj)[:80], gvs, mod))
        raise


it._ffi_transform_api.RunPass = wrap

sys.argv = [
    "mlc_llm",
    "compile",
    "/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC/mlc-chat-config.json",
    "--device",
    "webgpu",
    "-o",
    "/tmp/dump-only.wasm",
]
import runpy  # noqa: E402

try:
    runpy.run_module("mlc_llm.__main__", run_name="__main__")
    print("COMPILE COMPLETED UNEXPECTEDLY")
    sys.exit(0)
except Exception:
    print("=== FULL UNFILTERED TRACEBACK (last 200 lines) ===")
    tb = traceback.format_exc().splitlines()
    for l in tb[-200:]:
        print(l)

print("\n=== exception captures (innermost first) ===")
for i, (name, gvs, mod) in enumerate(_CAPTURES):
    print(f"\n--- capture {i}: pass={name} funcs={len(gvs)} {gvs[:3]}")
    if len(gvs) == 1:
        gv = mod.get_global_vars()[0]
        print(f"--- func {gv} type={type(mod[gv]).__name__}")
        try:
            print(mod[gv].script())
        except Exception as e2:
            print("script failed:", str(e2)[:120])
