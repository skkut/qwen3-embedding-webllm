#!/usr/bin/env python3
"""Replicate FuseDequantizeTranspose's new_func construction per dequantize
func and call s_tir.renew_defs on each, to find the double-def and its Var."""
import sys

import tvm
import tvm.ir.transform as it
from tvm import s_tir, tirx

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
    print("COMPILE FAILED (expected):", str(e)[:80])

mod = _MOD[0]
print("module funcs:", len(mod.get_global_vars()))

for gv in mod.get_global_vars():
    f = mod[gv]
    if not isinstance(f, tirx.PrimFunc):
        continue
    if not gv.name_hint.startswith("dequantize"):
        continue
    print(f"\n=== {gv} ===")
    try:
        # replicate the pass's structural checks
        allocs = f.body.block.alloc_buffers
        seq = f.body.block.body
        ok = (
            len(allocs) == 1
            and isinstance(seq, tirx.SeqStmt)
            and len(seq) == 2
            and isinstance(seq[1], tirx.For)
            and isinstance(seq[1].body.body, tirx.SBlockRealize)
            and seq[1].body.body.block.name_hint == "T_transpose"
        )
        print("  structural checks pass:", ok)
        if not ok:
            print("  allocs:", len(allocs), "seq:", type(seq).__name__,
                  len(seq) if isinstance(seq, tirx.SeqStmt) else "?",
                  "seq[1]:", type(seq[1]).__name__ if isinstance(seq, tirx.SeqStmt) else "?")
            continue
        new_func_buffers = [f.buffer_map[v] for v in f.params]
        orig_last = new_func_buffers[-1]
        new_func_buffers[-1] = allocs[0]
        print("  params:", len(new_func_buffers),
              "last replaced:", str(orig_last.name) != str(allocs[0].name))
        print("  last param data var id:", allocs[0].data.id_())
        print("  alloc_buffer data var id:", allocs[0].data.id_())
        print("  same object:", allocs[0].data.same_as(allocs[0].data))
        new_func = tirx.PrimFunc(
            params=new_func_buffers,
            body=tirx.SBlockRealize(
                iter_values=[],
                predicate=True,
                block=tirx.SBlock(
                    iter_vars=[],
                    reads=[],
                    writes=[],
                    name_hint="root",
                    body=f.body.block.body[0],
                ),
            ),
        )
        new_func = s_tir.renew_defs(new_func)
        print("  RENEW OK")
    except Exception as e:
        print("  RENEW FAIL:", str(e)[:300])
        print("  === func script ===")
        print(f.script())
