#!/usr/bin/env python3
"""Isolate the failing pass: capture the module at the sequential input, run
DispatchKVCacheCreation on it standalone, then RenewDefs every PrimFunc of the
output to find which one BindTarget would choke on.
"""
import sys
import traceback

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
print("input funcs:", [str(g) for g in mod.get_global_vars()])

# ---- run DispatchKVCacheCreation standalone ----
import tvm

from mlc_llm.compiler_pass.dispatch_kv_cache_creation import DispatchKVCacheCreation

target = tvm.target.Target("webgpu")
meta = {}
p = DispatchKVCacheCreation(target, False, meta)
try:
    mod2 = p(mod)
    print("DISPATCH OK; kv_cache metadata:", meta.get("kv_cache"))
except Exception:
    print("DISPATCH FAILED:")
    traceback.print_exc(limit=10)
    sys.exit(0)

print("post-dispatch funcs:", [str(g) for g in mod2.get_global_vars()])

renew = tvm.get_global_func("s_tir.RenewDefs")
for gv in mod2.get_global_vars():
    f = mod2[gv]
    if not isinstance(f, tvm.tirx.PrimFunc):
        continue
    try:
        renew(f)
        print(f"OK    {gv}")
    except Exception as e:
        print(f"FAIL  {gv}: {str(e)[:200]}")
