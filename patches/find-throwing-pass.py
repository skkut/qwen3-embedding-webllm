#!/usr/bin/env python3
"""Log every RunPass invocation during the real compile to find the exact
pass whose RenewDefs call throws, plus the module state at failure."""
import sys

import tvm
import tvm.ir.transform as it

orig_run = it._ffi_transform_api.RunPass
_LOG = []
_MOD = []


def wrap(pass_obj, mod):
    gvs = [str(gv) for gv in mod.get_global_vars()]
    _LOG.append((str(pass_obj)[:100], len(mod.get_global_vars()), gvs))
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
    print("COMPILE FAILED (expected):", str(e)[:150])
    import traceback

    tb = traceback.format_exc().splitlines()
    # keep only frames from mlc_llm / tvm python (skip runpy noise), last 25 lines
    interesting = [
        l for l in tb
        if any(k in l for k in ("mlc_llm/", "tvm/", "site-packages"))
    ]
    print("\n=== python-side stack (filtered) ===")
    for l in interesting[-25:]:
        print(l)

print("\n=== last 10 pass invocations before failure ===")
for name, n, gvs in _LOG[-10:]:
    print(f"  {n:4d} funcs  {name}  {gvs if n <= 3 else ''}")

mod = _MOD[0]
print("\n=== funcs in failing module ===")
for gv in mod.get_global_vars():
    f = mod[gv]
    print(f"  {gv}  ({type(f).__name__})")
