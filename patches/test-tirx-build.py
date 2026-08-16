#!/usr/bin/env python3
"""Reproduce FoldConstant's tirx.build per PrimFunc to find which func's CPU
build throws RenewDefs."""
import sys

import tvm
import tvm.ir.transform as it

orig_run = it._ffi_transform_api.RunPass
_MOD = []


def wrap(pass_obj, mod):
    try:
        return orig_run(pass_obj, mod)
    except Exception:
        _MOD.append(mod)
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
except Exception as e:
    print("COMPILE FAILED (expected):", str(e)[:120])

mod = _MOD[0]
build = tvm.get_global_func("tirx.build")
cpu = tvm.target.Target("llvm")

print("\n=== tirx.build per PrimFunc (FoldConstant reproduction) ===")
for gv in mod.get_global_vars():
    f = mod[gv]
    if not isinstance(f, tvm.tirx.PrimFunc):
        continue
    f2 = f.with_attr("global_symbol", "tir_function")
    try:
        rt = build(f2, cpu)
        print(f"  BUILD OK    {gv}")
    except Exception as e:
        print(f"  BUILD FAIL  {gv}: {str(e)[:130]}")
