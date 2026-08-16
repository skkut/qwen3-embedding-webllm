#!/usr/bin/env python3
"""Run the REAL tvm.relax.transform.FuseTIR pass on the module captured at
compile failure (i.e. the post-FuseOps module) and reproduce the RenewDefs error.
"""
import sys
import traceback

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
    print("COMPILE FAILED (expected):", str(e)[:200])

mod = _MOD[0]
print("caught module:", len(mod.get_global_vars()), "funcs")

# count primitive relax funcs
n_prim = 0
for gv in mod.get_global_vars():
    f = mod[gv]
    if isinstance(f, tvm.relax.Function):
        try:
            if f.attrs.get_int("Primitive") == 1:
                n_prim += 1
        except Exception:
            pass
print("primitive relax funcs:", n_prim)

# Now run the REAL FuseTIR pass, one func at a time via module surgery:
# try the full pass first
try:
    m2 = tvm.relax.transform.FuseTIR()(mod)
    print("FuseTIR FULL PASS OK")
except Exception as e:
    print("FuseTIR FULL PASS THREW:", str(e)[:300])
    traceback.print_exc(limit=3)

    # bisect: drop kPrimitive funcs one at a time
    prim_gvs = []
    for gv in mod.get_global_vars():
        f = mod[gv]
        if isinstance(f, tvm.relax.Function):
            try:
                if f.attrs.get_int("Primitive") == 1:
                    prim_gvs.append(gv)
            except Exception:
                pass
    for skip in prim_gvs:
        m3 = tvm.ir.IRModule()
        for gv in mod.get_global_vars():
            if gv != skip:
                m3[gv] = mod[gv]
        try:
            tvm.relax.transform.FuseTIR()(m3)
            print(f"  dropping {skip} -> FuseTIR OK  <== CULPRIT")
        except Exception as e2:
            print(f"  dropping {skip} -> still throws ({str(e2)[:60]})")
