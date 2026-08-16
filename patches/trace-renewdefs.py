#!/usr/bin/env python3
"""Override the s_tir.RenewDefs FFI function to log every call (func name,
params count) including C++-originated calls via get_global_func."""
import sys
import traceback

import tvm

orig_renew = tvm.get_global_func("s_tir.RenewDefs")


def renew_wrapper(func):
    name = "?"
    try:
        try:
            name = func.attrs.get_str("global_symbol", "?")
        except Exception:
            name = "?"
        params_n = len(func.params)
        print(f"\n[RENEWDEFS CALL] func={name} params={params_n}", flush=True)
        if name == "?" or True:
            for l in traceback.extract_stack()[-10:-1]:
                print(f"    {l.filename}:{l.lineno} {l.name}", flush=True)
        return orig_renew(func)
    except Exception as e:
        print(f"[RENEWDEFS THREW] func={name}: {str(e)[:200]}", flush=True)
        raise


tvm.register_global_func("s_tir.RenewDefs", renew_wrapper, override=True)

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
    print("COMPILE FAILED:", str(e)[:150])
