#!/usr/bin/env python3
"""Diagnostic: wrap tvm.ir.transform RunPass so the PASS that throws dumps its
input module (the failing PrimFunc for s_tir RenewDefs) to /tmp/fail_mod.py.
"""
import sys

import tvm.ir.transform as it

orig_run = it._ffi_transform_api.RunPass


def wrap(pass_obj, mod):
    try:
        return orig_run(pass_obj, mod)
    except Exception:
        with open("/tmp/fail_mod.py", "w", encoding="utf-8") as f:
            try:
                f.write(mod.script())
            except Exception:  # pragma: no cover - str fallback
                f.write(str(mod))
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

runpy.run_module("mlc_llm.__main__", run_name="__main__")
