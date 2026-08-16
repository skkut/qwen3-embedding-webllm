#!/usr/bin/env python3
"""One-shot: (1) run the compile so the failing module dumps to /tmp/fail_mod.py;
(2) load it, call s_tir.RenewDefs on every func to find which one throws, and
report the first double-def (object identity AND structural) in RenewDefs order.
"""
import os
import sys
import traceback

# ---- part 1: dump the failing module (same wrapper as dump-fail-func.py) ----
import tvm.ir.transform as it

orig_run = it._ffi_transform_api.RunPass
_FAILED_MOD = []


def wrap(pass_obj, mod):
    try:
        return orig_run(pass_obj, mod)
    except Exception:
        import traceback

        print("\n!!!! PASS FAILED:", str(pass_obj)[:200])
        traceback.print_exc(limit=25)
        _FAILED_MOD.append(mod)  # keep the object in-process, no file round-trip
        with open("/tmp/fail_mod.py", "w", encoding="utf-8") as f:
            try:
                f.write(mod.script())
            except Exception:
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

try:
    runpy.run_module("mlc_llm.__main__", run_name="__main__")
    print("COMPILE COMPLETED UNEXPECTEDLY (no failure)")
    sys.exit(0)
except Exception as e:
    print("COMPILE FAILED:", str(e)[:200])
    print("dumped to /tmp/fail_mod.py")

# ---- part 2: analyze the failing module (same process) ----
import tvm
from tvm import tirx

mod = _FAILED_MOD[0] if _FAILED_MOD else None
if mod is None:  # fallback: load the script dump
    from tvm.script import ir as I  # noqa: F401  (preamble the dump omits)

    ns = {}
    exec(open("/tmp/fail_mod.py", encoding="utf-8").read(), ns)
    for k, v in ns.items():
        if isinstance(v, tvm.ir.IRModule):
            mod = v
            break
assert mod is not None, "no IRModule captured"
print("module funcs:", [str(g) for g in mod.get_global_vars()])

renew = tvm.get_global_func("s_tir.RenewDefs")
failing = []
for gv in mod.get_global_vars():
    f = mod[gv]
    try:
        renew(f)
        print(f"OK    {gv}")
    except Exception:
        failing.append((gv, f))
        print(f"FAIL  {gv}: {str(sys.exc_info()[1])[:200]}")

for gv, f in failing:
    print("=" * 60)
    print("ANALYZING", gv)
    # def sites in RenewDefs order: params, buf shape vars, buf data/strides,
    # then body pre-order (Bind, For, SBlock iter_vars/alloc/match buffers)
    defs = []

    def add(kind, obj):
        for pk, po in defs:
            if po.same_as(obj):
                print(f"  SAME-OBJECT DOUBLE DEF: {kind} {obj} == earlier {pk} {po}")
                return True
            if isinstance(po, type(obj)):
                try:
                    tvm.ir.assert_structural_equal(po, obj)
                    print(f"  STRUCTURAL DOUBLE DEF: {kind} {obj} == earlier {pk} {po}")
                    return True
                except Exception:
                    pass
        defs.append((kind, obj))
        return False

    for p in f.params:
        add("param", p)
    for p in f.params:
        buf = f.buffer_map.get(p)
        if buf is None:
            continue
        for e in buf.shape:
            if isinstance(e, tirx.PrimVar):
                add("buf_shape", e)
    for p in f.params:
        buf = f.buffer_map.get(p)
        if buf is None:
            continue
        add("buf", buf)
        add("buf_data", buf.data)
        for e in buf.strides:
            if isinstance(e, tirx.Var):
                add("buf_stride", e)
        if isinstance(buf.elem_offset, tirx.Var):
            add("buf_elem", buf.elem_offset)

    def visit(stmt):
        cls = stmt.__class__.__name__
        if cls == "Bind":
            add("bind", stmt.var)
        elif cls == "For":
            add("for", stmt.loop_var)
        elif cls == "SBlock":
            for iv in stmt.iter_vars:
                add("sblock_iter", iv)
            for b in stmt.alloc_buffers:
                add("alloc", b)
                add("alloc_data", b.data)
                for e in b.strides:
                    if isinstance(e, tirx.Var):
                        add("alloc_stride", e)
                if isinstance(b.elem_offset, tirx.Var):
                    add("alloc_elem", b.elem_offset)
            for mb in stmt.match_buffers:
                add("match", mb.buffer)
                add("match_data", mb.buffer.data)
                for e in mb.buffer.strides:
                    if isinstance(e, tirx.Var):
                        add("match_stride", e)
                if isinstance(mb.buffer.elem_offset, tirx.Var):
                    add("match_elem", mb.buffer.elem_offset)

    tirx.stmt_functor.pre_order_visit(f.body, visit)
    print(f"  {len(defs)} def sites walked, no double def found")
