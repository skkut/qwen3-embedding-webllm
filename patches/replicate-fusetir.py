#!/usr/bin/env python3
"""Replicate FusedTIRConstructor+ConstructFunc in Python, per kPrimitive func,
then run s_tir.RenewDefs on the reconstructed merged func and walk def sites to
find the exact same-object double-def that makes the real compile fail.
"""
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

# ---- replicate pipeline up to FuseOps (same as find-bad-fused-func.py) ----
target = tvm.target.Target("webgpu")
METADATA = {
    "model_type": "qwen3-embedding",
    "quantization": "q4f16_1",
    "context_window_size": 1024,
    "sliding_window_size": -1,
    "attention_sink_size": -1,
    "prefill_chunk_size": 1024,
    "tensor_parallel_shards": 1,
    "pipeline_parallel_stages": 1,
    "disaggregation": False,
    "kv_state_kind": "kv_cache",
    "max_batch_size": 8,
    "active_vocab_size": 151665,
    "model_task": "embedding",
    "embedding_metadata": {"model_type": "decoder", "pooling_strategy": "last", "normalize": True},
}

from mlc_llm.compiler_pass.attach_embedding_allocator import (  # noqa: E402
    AttachAllocEmbeddingTensorFunc,
)
from mlc_llm.compiler_pass.attach_logit_processor import AttachLogitProcessFunc  # noqa: E402
from mlc_llm.compiler_pass.attach_sampler import AttachGPUSamplingFunc  # noqa: E402
from mlc_llm.compiler_pass.attach_softmax_with_temperature import (  # noqa: E402
    AttachSoftmaxWithTemperature,
)
from mlc_llm.compiler_pass.attach_spec_decode_aux_funcs import (  # noqa: E402
    AttachSpecDecodeAuxFuncs,
)
from mlc_llm.compiler_pass.attach_support_info import (  # noqa: E402
    AttachAdditionalPrimFuncs,
    AttachCUDAGraphSymbolicCaptureHints,
    AttachMemoryPlanAttr,
    AttachPipelineParallelStages,
    AttachSequenceLengthPaddingFactor,
    AttachVariableBounds,
)
from mlc_llm.compiler_pass.dispatch_kv_cache_creation import (  # noqa: E402
    DispatchKVCacheCreation,
)
from mlc_llm.compiler_pass.dispatch_triton_kernel import DispatchTritonKernel  # noqa: E402
from mlc_llm.compiler_pass.fuse_add_norm import FuseAddRMSNorm  # noqa: E402
from mlc_llm.compiler_pass.fuse_dequantize_transpose import (  # noqa: E402
    FuseDequantizeTranspose,
)
from mlc_llm.compiler_pass.fuse_ft_dequantize_matmul_epilogue import (  # noqa: E402
    FuseFTDequantizeEpilogue,
)
from mlc_llm.compiler_pass.fuse_transpose_matmul import FuseTransposeMatmul  # noqa: E402

seq_passes = [
    DispatchKVCacheCreation(target, False, METADATA),
    AttachSoftmaxWithTemperature(target, METADATA),
    AttachVariableBounds({"batch_size": 8}),
    AttachCUDAGraphSymbolicCaptureHints({}),
    AttachPipelineParallelStages(1),
    AttachLogitProcessFunc(target),
    AttachAdditionalPrimFuncs({}),
    AttachAllocEmbeddingTensorFunc(METADATA),
    AttachGPUSamplingFunc(target, {"batch_size": 8}),
    AttachSpecDecodeAuxFuncs(1),
    AttachMemoryPlanAttr(),
    AttachSequenceLengthPaddingFactor(target, METADATA),
    tvm.tirx.transform.BindTarget(target),
    DispatchTritonKernel(target),
    FuseFTDequantizeEpilogue(),
    FuseDequantizeTranspose(),
    FuseAddRMSNorm(target),
    FuseTransposeMatmul(),
    tvm.relax.backend.DispatchSampling(),
    tvm.relax.backend.DispatchSortScan(),
    tvm.relax.transform.LegalizeOps(),
    tvm.relax.transform.AnnotateTIROpPattern(),
    tvm.relax.transform.FoldConstant(),
    tvm.relax.transform.FuseOps(),
]
m = mod
with tvm.target.Target("webgpu"):
    for p in seq_passes:
        m = p(m)

tirx = tvm.tirx
P = tirx.tir if hasattr(tirx, "tir") else tirx


def is_primitive(f):
    try:
        return bool(f.attrs) and f.attrs.get_int("Primitive") == 1
    except Exception:
        return False


def s_eq(a, b):
    try:
        tvm.ir.assert_structural_equal(a, b)
        return True
    except Exception:
        return False


def primvar(e):
    return e if isinstance(e, tirx.PrimVar) else None


# pointer type for p_ params: from the first buffer param of any module PrimFunc
# (str() is "T.handle("dtype", "scope")"; fall back to decl_buffer's data var ty,
#  proven valid by probe-api2.py: tirx.PrimFunc([decl_buffer(...).data], ...) works)
SAMPLE_PTR = None
for gv0 in m.get_global_vars():
    pf0 = m[gv0]
    if isinstance(pf0, tirx.PrimFunc) and pf0.params:
        for pp in pf0.params:
            s = str(pp.ty)
            if s.startswith("handle") or "Pointer" in s or s.startswith("T.handle"):
                SAMPLE_PTR = pp.ty
                break
        if SAMPLE_PTR is not None:
            break
if SAMPLE_PTR is None:
    SAMPLE_PTR = tirx.decl_buffer([1], "float32", "p_tmp").data.ty

VOID = None
for gv0 in m.get_global_vars():
    pf0 = m[gv0]
    if isinstance(pf0, tirx.PrimFunc):
        VOID = pf0.ret_type
        break


def unique_name(base, names):
    n = base + "_intermediate"
    i = 0
    while n in names:
        i += 1
        n = base + "_intermediate_" + str(i)
    names.add(n)
    return n


# ---------- 1. symbolic var matcher ----------
class SymbolicVarMatcher:
    def __init__(self):
        self.var_remap = {}

    def match_pair(self, lhs, rhs):
        if isinstance(lhs, tirx.Var) and isinstance(rhs, tirx.Var):
            if lhs.same_as(rhs):
                return
            if lhs in self.var_remap:
                target = self.var_remap[lhs]
                if not target.same_as(rhs):
                    self.match_pair(target, rhs)
            else:
                self.var_remap[lhs] = rhs
        elif isinstance(lhs, tirx.Var):
            pass  # callee sym var bound to a concrete value: no remap

    def match(self, lhs_list, rhs_list):
        for a, b in zip(lhs_list, rhs_list):
            if not a.same_as(b):
                self.match_pair(a, b)


# ---------- 2. substitution (port of FuseTIRBufferSubstitutor) ----------
class Substitutor:
    def __init__(self, buffer_map, symbolic_remap):
        self.buffer_remap = dict(buffer_map)
        self.var_remap = dict(symbolic_remap)
        for src, tgt in buffer_map.items():
            self.var_remap[src.data] = tgt.data

    def substitute_buffer(self, buf):
        return self.buffer_remap.get(buf, buf)

    def substitute_alloc_buffer(self, buf):
        assert buf not in self.buffer_remap, "alloc buffer already remapped"
        shape = [self.sub_expr(e) for e in buf.shape]
        strides = [self.sub_expr(e) for e in buf.strides]
        elem = self.sub_expr(buf.elem_offset)
        if (
            all(s.same_as(b) for s, b in zip(shape, buf.shape))
            and all(s.same_as(b) for s, b in zip(strides, buf.strides))
            and elem.same_as(buf.elem_offset)
        ):
            return buf
        nb = tirx.decl_buffer(shape, buf.dtype, buf.name, buf.scope, data=buf.data)
        self.buffer_remap[buf] = nb
        return nb

    def sub_expr(self, e):
        if isinstance(e, tirx.Var):
            return self.var_remap.get(e, e)
        if isinstance(e, tirx.BufferLoad):
            b = self.substitute_buffer(e.buffer)
            idx = [self.sub_expr(i) for i in e.indices]
            return tirx.BufferLoad(b, idx)
        if type(e).__name__ == "Let":
            # Let(var, value, body) — child_nodes order is (value, body), ctor needs var first
            return P.Let(e.var, self.sub_expr(e.value), self.sub_expr(e.body))
        children = list(e.child_nodes()) if hasattr(e, "child_nodes") else []
        if not children:
            return e  # leaf (IntImm, PrimExpr consts, ...)
        newc = [self.sub_expr(c) for c in children]
        if all(c.same_as(n) for c, n in zip(children, newc)):
            return e
        cls = type(e).__name__
        ctor = getattr(tirx, cls, None) or getattr(P, cls, None)
        if ctor is None:
            raise RuntimeError(f"no ctor for expr {cls}")
        return ctor(*newc)

    def sub_stmt(self, s):
        cls = type(s).__name__
        if cls == "BufferStore":
            b = self.substitute_buffer(s.buffer)
            idx = [self.sub_expr(i) for i in s.indices]
            v = self.sub_expr(s.value)
            return tirx.BufferStore(b, v, idx)
        if cls == "SBlock":
            allocs = [self.substitute_alloc_buffer(b) for b in s.alloc_buffers]
            match_buffers = []
            for mb in s.match_buffers:
                src = self.substitute_buffer(mb.source.buffer)
                tgt = self.substitute_alloc_buffer(mb.buffer)
                region = [self.sub_expr(x) for x in mb.source.region]
                match_buffers.append(tirx.MatchBufferRegion(tgt, tirx.BufferRegion(src, region)))
            reads = [
                tirx.BufferRegion(
                    self.substitute_buffer(br.buffer), [self.sub_expr(x) for x in br.region]
                )
                for br in s.reads
            ]
            writes = [
                tirx.BufferRegion(
                    self.substitute_buffer(br.buffer), [self.sub_expr(x) for x in br.region]
                )
                for br in s.writes
            ]
            body = self.sub_stmt(s.body)
            return tirx.SBlock(
                s.iter_vars,
                reads,
                writes,
                s.name_hint,
                body,
                alloc_buffers=allocs,
                match_buffers=match_buffers,
                annotations=s.annotations,
            )
        if cls == "SBlockRealize":
            iters = [self.sub_expr(v) for v in s.iter_values]
            pred = self.sub_expr(s.predicate)
            return tirx.SBlockRealize(iters, pred, self.sub_stmt(s.block))
        if cls == "SeqStmt":
            seq = [self.sub_stmt(x) for x in s.seq]
            if len(seq) == 1:
                return seq[0]
            return tirx.SeqStmt(seq)
        if cls == "For":
            # fork signature: For(loop_var, min, extent, kind, body, ...)
            return P.For(
                s.loop_var, self.sub_expr(s.min), self.sub_expr(s.extent), s.kind,
                self.sub_stmt(s.body),
            )
        if cls == "Bind":
            # fork signature: Bind(var, value, span) — no body
            return P.Bind(s.var, self.sub_expr(s.value))
        if cls == "Let":
            # fork signature: Let(var, value, body: Expr, span) — an expr, not a stmt
            return P.Let(s.var, self.sub_expr(s.value), self.sub_expr(s.body))
        if cls == "Evaluate":
            return P.Evaluate(self.sub_expr(s.value))
        if cls == "IfThenElse":
            return P.IfThenElse(
                self.sub_expr(s.condition), self.sub_stmt(s.then_case), self.sub_stmt(s.else_case)
            )
        if cls == "Allocate":
            return P.Allocate(
                self.substitute_buffer(s.buffer),
                s.dtype,
                [self.sub_expr(x) for x in s.extents],
                self.sub_expr(s.condition),
                self.sub_stmt(s.body),
            )
        if cls == "AssertStmt":
            return P.AssertStmt(self.sub_expr(s.condition), self.sub_expr(s.message), self.sub_stmt(s.body))
        if cls == "AttrStmt":
            return P.AttrStmt(s.node, s.attr_key, self.sub_expr(s.value), self.sub_stmt(s.body))
        if cls == "Return":
            return P.Return(self.sub_expr(s.value))
        children = list(s.child_nodes())
        newc = [
            self.sub_stmt(c) if isinstance(c, tirx.Stmt) else self.sub_expr(c) for c in children
        ]
        if all(c.same_as(n) for c, n in zip(children, newc)):
            return s
        ctor = getattr(P, cls, None)
        if ctor is None:
            raise RuntimeError(f"no ctor for stmt {cls}")
        return ctor(*newc)


# ---------- 3. walk def sites in RenewDefs order ----------
def find_double_def(func):
    defs = []

    def check(kind, obj):
        for pk, po in defs:
            if po.same_as(obj):
                return (pk, po, kind, obj)
        defs.append((kind, obj))
        return None

    for p in func.params:
        r = check("param", p)
        if r:
            return r
    for p in func.params:
        buf = func.buffer_map.get(p)
        if buf is None:
            continue
        for e in buf.shape:
            v = primvar(e)
            if v is not None:
                r = check("buf_shape", v)
                if r:
                    return r
    for p in func.params:
        buf = func.buffer_map.get(p)
        if buf is None:
            continue
        for kind, obj in (("buf", buf), ("buf_data", buf.data)):
            r = check(kind, obj)
            if r:
                return r
        for e in buf.strides:
            if isinstance(e, tirx.Var):
                r = check("buf_stride", e)
                if r:
                    return r
        if isinstance(buf.elem_offset, tirx.Var):
            r = check("buf_elem", buf.elem_offset)
            if r:
                return r

    def visit(stmt):
        cls = type(stmt).__name__
        if cls == "Bind":
            r = check("bind", stmt.var)
            if r:
                return r
        elif cls == "For":
            r = check("for", stmt.loop_var)
            if r:
                return r
        elif cls == "SBlock":
            for iv in stmt.iter_vars:
                r = check("sblock_iter", iv)
                if r:
                    return r
            for b in stmt.alloc_buffers:
                for kind, obj in (("alloc", b), ("alloc_data", b.data)):
                    r = check(kind, obj)
                    if r:
                        return r
            for mb in stmt.match_buffers:
                for kind, obj in (("match", mb.buffer), ("match_data", mb.buffer.data)):
                    r = check(kind, obj)
                    if r:
                        return r
                if mb.source is not None:
                    r = check("match_src", mb.source.buffer)
                    if r:
                        return r
        for child in stmt.child_nodes():
            if isinstance(child, tirx.Stmt):
                r = visit(child)
                if r:
                    return r
        return None

    return visit(func.body)


# ---------- 4. per-kPrimitive-func replication ----------
def flatten_exprs(expr):
    if isinstance(expr, tvm.relax.Tuple):
        out = []
        for x in expr.fields:
            out.extend(flatten_exprs(x))
        return out
    return [expr]


def flatten_types(ty):
    if hasattr(ty, "fields") and ty.__class__.__name__.endswith("TupleType"):
        out = []
        for x in ty.fields:
            out.extend(flatten_types(x))
        return out
    return [ty]


def shape_values(ty):
    shp = ty.shape
    return list(shp.values) if hasattr(shp, "values") else list(shp)


def replicate(gv):
    f = m[gv]
    body = f.body
    bindings = []
    for blk in body.blocks:
        for b in blk.bindings:
            bindings.append(b)
    final_var = body.body

    # --- 4a. RelaxToTIRVarMapCollector ---
    relax_to_tir = {}

    def collect_mapping(call, lhs_var, in_place):
        pf = m[call.args[0]]
        if not isinstance(pf, tirx.PrimFunc):
            return
        bm = pf.buffer_map
        args = flatten_exprs(call.args[1])
        results = flatten_exprs(lhs_var)
        num_inputs = len(args)
        if in_place:
            output_idxs = list(call.attrs.inplace_indices)
        else:
            output_idxs = list(range(num_inputs, num_inputs + len(results)))
        for i, p in enumerate(pf.params):
            buf = bm.get(p)
            if buf is None:
                continue
            if i < num_inputs:
                rv = args[i]
                if isinstance(rv, tvm.relax.Var):
                    if id(rv) in relax_to_tir and not s_eq(relax_to_tir[id(rv)], buf):
                        print(
                            f"    [collect_mapping] INCONSISTENT {str(rv)[:40]}: "
                            f"stored={str(relax_to_tir[id(rv)])[:100]} new={str(buf)[:100]}"
                        )
                    relax_to_tir[id(rv)] = buf
            if i in output_idxs:
                rv = results[output_idxs.index(i)]
                if id(rv) in relax_to_tir and not s_eq(relax_to_tir[id(rv)], buf):
                    print(
                        f"    [collect_mapping] INCONSISTENT(out) {str(rv)[:40]}: "
                        f"stored={str(relax_to_tir[id(rv)])[:100]} new={str(buf)[:100]}"
                    )
                relax_to_tir[id(rv)] = buf

    for b in bindings:
        val = b.value
        if isinstance(val, tvm.relax.Call) and val.op.name in (
            "relax.call_tir",
            "relax.call_tir_inplace",
        ):
            collect_mapping(val, b.var, val.op.name == "relax.call_tir_inplace")

    # --- 4b. params from relax params ---
    func_info = {
        "params": [],
        "buffer_map": {},
        "expr2buffers": {},
        "alloc_buffers": [],
        "output_buffers": set(),
        "bodies": [],
        "buffer_subst_map": {},
        "symbolic_var_remap": {},
    }
    matcher = SymbolicVarMatcher()

    for rp in f.params:
        ty = getattr(rp, "struct_info", None)
        if ty is None:
            print(f"    [param] {type(rp).__name__} {getattr(rp, 'name_hint', '?')} "
                  f"attrs: {[a for a in dir(rp) if not a.startswith('_')][:20]}")
            ty = getattr(rp, "type", None)
        if ty.__class__.__name__ == "TensorStructInfo":
            shape = shape_values(ty)
            scope = relax_to_tir[id(rp)].scope if id(rp) in relax_to_tir else ""
            buf = tirx.decl_buffer(shape, ty.dtype, rp.name, scope)
            pv = tirx.Var("p_" + buf.name, SAMPLE_PTR)
            func_info["params"].append(pv)
            func_info["buffer_map"][pv] = buf
            func_info["expr2buffers"][id(rp)] = [buf]
        else:
            func_info["params"].append(rp)
            func_info["expr2buffers"][id(rp)] = []

    # --- 4c. per-call processing ---
    alloc_names = set()
    inplace_indices = set()

    def process_call(call, lhs_var):
        pf = m[call.args[0]]
        renewed = renew(pf)
        root = renewed.body.block
        func_info["bodies"].append(root.body)
        func_info["alloc_buffers"].extend(root.alloc_buffers)
        # MapInputBuffer
        arg_list = flatten_exprs(call.args[1])
        call_bm = renewed.buffer_map
        for i, arg in enumerate(arg_list):
            if i >= len(renewed.params):
                break
            p = renewed.params[i]
            buf = call_bm.get(p)
            if buf is None:
                continue
            if isinstance(arg, tvm.relax.Var) and id(arg) in func_info["expr2buffers"]:
                targets = func_info["expr2buffers"][id(arg)]
                if targets:
                    matcher.match(list(buf.shape), list(targets[0].shape))
                    func_info["buffer_subst_map"][buf] = targets[0]
        # AllocateIntermediateBuffer
        ty_args = call.ty_args
        out_tys = flatten_types(ty_args[0]) if ty_args else []
        is_inplace = call.op.name == "relax.call_tir_inplace"
        num_inputs = len(arg_list)
        if is_inplace:
            output_idxs = list(call.attrs.inplace_indices)
        else:
            output_idxs = list(range(num_inputs, num_inputs + len(out_tys)))
        output_buffers = []
        for k, oi in enumerate(output_idxs):
            op = renewed.params[oi]
            buf = call_bm.get(op)
            if is_inplace and oi < num_inputs:
                output_buffers.append(func_info["buffer_subst_map"][buf])
                continue
            new_shape = shape_values(out_tys[k])
            new_name = unique_name(buf.name, alloc_names)
            nb = tirx.decl_buffer(new_shape, buf.dtype, new_name, scope=buf.scope, data=buf.data)
            func_info["alloc_buffers"].append(nb)
            output_buffers.append(nb)
            matcher.match(list(buf.shape), new_shape)
            func_info["buffer_subst_map"][buf] = nb
        func_info["expr2buffers"][id(lhs_var)] = output_buffers

    for b in bindings:
        val = b.value
        if isinstance(val, tvm.relax.Call) and val.op.name in (
            "relax.call_tir",
            "relax.call_tir_inplace",
        ):
            process_call(val, b.var)

    # --- 4d. outputs (p_output) ---
    out_buffers = func_info["expr2buffers"].get(id(final_var), [])
    input_buf_ids = {id(b) for b in func_info["buffer_map"].values()}
    out_idx = 0
    for b in out_buffers:
        if id(b) in input_buf_ids:
            continue
        pv = tirx.Var("p_output" + str(out_idx), SAMPLE_PTR)
        out_idx += 1
        func_info["buffer_map"][pv] = b
        func_info["params"].append(pv)
        func_info["output_buffers"].add(id(b))

    # --- 4e. ConstructFunc ---
    subst = Substitutor(func_info["buffer_subst_map"], func_info["symbolic_var_remap"])
    allocs = []
    for b in func_info["alloc_buffers"]:
        if id(b) not in func_info["output_buffers"]:
            allocs.append(subst.substitute_alloc_buffer(b))
    merged = func_info["bodies"][0] if len(func_info["bodies"]) == 1 else tirx.SeqStmt(func_info["bodies"])
    merged = subst.sub_stmt(merged)
    root_sb = tirx.SBlock([], [], [], "root", merged, None, allocs)
    sbr = tirx.SBlockRealize([], tvm.tirx.IntImm("bool", True), root_sb)
    bm = tvm.ir.Map({k: v for k, v in func_info["buffer_map"].items()})
    return tirx.PrimFunc(func_info["params"], sbr, VOID, bm)


# ---------- 5. run over kPrimitive funcs in module order ----------
print("=== replicating ConstructFunc per kPrimitive func (module order) ===")
for gv in m.get_global_vars():
    f = m[gv]
    if not isinstance(f, tvm.relax.Function) or not is_primitive(f):
        continue
    try:
        fused = replicate(gv)
    except Exception as e:
        print(f"  REPLICA ERROR {gv}: {str(e)[:160]}")
        import traceback

        traceback.print_exc(limit=4)
        continue
    try:
        renew(fused)
        print(f"  OK  {gv}  (fused params: {len(fused.params)})")
    except Exception as e:
        print(f"  RENEW FAIL {gv}: {str(e)[:150]}")
        d = find_double_def(fused)
        if d:
            pk, po, k, o = d
            print(f"    DOUBLE-DEF: {k} {o} == earlier {pk} {po}")
        else:
            print("    (no same-object double found in walk)")
print("done")
