#!/usr/bin/env python3
"""RenewDefs every PrimFunc of the original 19-func module to find the culprit."""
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
renew = tvm.get_global_func("s_tir.RenewDefs")

print("\n=== RenewDefs per PrimFunc ===")
culprit = None
for gv in mod.get_global_vars():
    f = mod[gv]
    if not isinstance(f, tvm.tirx.PrimFunc):
        continue
    try:
        renew(f)
        print(f"  OK    {gv}")
    except Exception as e:
        culprit = gv
        print(f"  RENEW FAIL  {gv}: {str(e)[:120]}")

if culprit is not None:
    print(f"\nCULPRIT: {culprit}")
    print(mod[culprit].script())
