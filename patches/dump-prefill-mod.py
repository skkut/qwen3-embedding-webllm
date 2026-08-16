#!/usr/bin/env python3
"""Diagnostic: run the compile with rx.analysis.well_formed monkeypatched to
dump the exported module IR just before the check fires (or after it passes).
"""
import sys

import tvm.relax.analysis as ra

orig_well_formed = ra.well_formed


def dump_well_formed(mod, check_ty=True):
    with open("/tmp/prefill_mod.py", "w", encoding="utf-8") as f:
        f.write(mod.script())
    print("DUMPED /tmp/prefill_mod.py")
    return orig_well_formed(mod, check_ty)


ra.well_formed = dump_well_formed

# mimic: python -m mlc_llm compile <config> --device webgpu -o <out>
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
