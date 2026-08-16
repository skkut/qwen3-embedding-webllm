#!/usr/bin/env python3
"""Reproduce the FuseTIR RenewDefs failure standalone on the attention kernel,
and if it fails, walk the kernel in RenewDefs' def order to find the FIRST
structurally-equal def pair (ffi::Map is structural-equality keyed, so two
Var("cur_L") from different scopes collide).
"""
import tvm
from tvm import tirx


def s_eq(a, b):
    try:
        tvm.ir.assert_structural_equal(a, b)
        return True
    except Exception:
        return False


def primvar(e):
    return e if isinstance(e, tirx.PrimVar) else None


def walk(func):
    """Yield def sites in RenewDefs' processing order.
    Each item: (kind, obj) where obj is a Var, IterVar, or Buffer.
    """
    # 1. params
    for p in func.params:
        yield ("param", p)
    # 2. buffer_map: shape vars (guarded -- simulate: only if not yet seen)
    for p in func.params:
        buf = func.buffer_map.get(p)
        if buf is None:
            continue
        for e in buf.shape:
            v = primvar(e)
            if v is not None:
                yield ("buf_shape", v)
    # 3. buffer_map buffers: data + strides + elem_offset defs
    for p in func.params:
        buf = func.buffer_map.get(p)
        if buf is None:
            continue
        yield ("buf", buf)
        yield ("buf_data", buf.data)
        for e in buf.strides:
            if isinstance(e, tirx.Var):
                yield ("buf_stride", e)
        if isinstance(buf.elem_offset, tirx.Var):
            yield ("buf_elem", buf.elem_offset)
    # 4. body, pre-order
    seen_buffers = set()

    def handle_buffer(buf, kind):
        # DefineBuffer: data/strides/elem_offset (remap-checked) + buffer key
        yield (kind, buf)
        yield (kind + "_data", buf.data)
        for e in buf.strides:
            if isinstance(e, tirx.Var):
                yield (kind + "_stride", e)
        if isinstance(buf.elem_offset, tirx.Var):
            yield (kind + "_elem", buf.elem_offset)

    def visit_stmt(stmt):
        if isinstance(stmt, tirx.tir.Bind):
            yield ("bind", stmt.var)
        elif isinstance(stmt, tirx.tir.For):
            yield ("for", stmt.loop_var)
        cls = stmt.__class__.__name__
        if cls == "SBlock":
            for iv in stmt.iter_vars:
                yield ("sblock_iter", iv)
            for b in stmt.alloc_buffers:
                yield from handle_buffer(b, "alloc")
            for mb in stmt.match_buffers:
                yield from handle_buffer(mb.buffer, "match")
        for child in stmt.child_nodes():
            if hasattr(child, "var") and isinstance(child, (tirx.tir.Bind, tirx.tir.For)):
                continue
            if child.__class__.__name__ == "SBlock":
                yield from visit_stmt(child)
            elif isinstance(child, tirx.tir.Stmt):
                yield from visit_stmt(child)

    yield from visit_stmt(func.body)


def main():
    target = tvm.target.Target("webgpu")
    from tvm.relax.frontend.nn.llm._prefill_kernels import _attention_sequence_prefill

    k = _attention_sequence_prefill(8, 32, 128, "float16", target, causal=1, sm_scale=128**-0.5)
    print("kernel built; scheduled:", k.attrs.get("tirx.is_scheduled"))

    # sanity: Var structural equality (name+type) as ffi::Map would see it
    print("Var eq (name+type):", s_eq(tirx.Var("cur_L", "int32"), tirx.Var("cur_L", "int32")))
    print("Var eq (diff name):", s_eq(tirx.Var("a", "int32"), tirx.Var("b", "int32")))

    f = tvm.get_global_func("s_tir.RenewDefs")
    try:
        f(k)
        print("RENEW_OK")
        return
    except Exception as e:
        print("RENEW_FAIL:", str(e)[:300])

    # find first structural collision in def order
    seen = []
    for kind, obj in walk(k):
        for (pkind, pobj) in seen:
            if s_eq(pobj, obj):
                print(f"COLLISION: {kind} {obj} == earlier {pkind} {pobj}")
                return
        seen.append((kind, obj))
    print("no structural collisions found in walk")


if __name__ == "__main__":
    main()
