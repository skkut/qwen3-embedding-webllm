#!/usr/bin/env python3
"""Replicate FusedTIRConstructor+ConstructFunc per kPrimitive func of a given
module, then RenewDefs each fused func to find the double-defined Var. Imported
by the pipeline bisect instrumentation."""
import tvm
import tvm.ir.transform as it

renew = tvm.get_global_func("s_tir.RenewDefs")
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


def get_ptr_and_ret(m):
    """SAMPLE_PTR type and VOID ret type from any PrimFunc in the module."""
    sample_ptr = None
    void = None
    for gv in m.get_global_vars():
        pf = m[gv]
        if not isinstance(pf, tirx.PrimFunc):
            continue
        for pp in pf.params:
            s = str(pp.ty)
            if s.startswith("handle") or "Pointer" in s or s.startswith("T.handle"):
                sample_ptr = pp.ty
                break
        if sample_ptr is not None:
            void = pf.ret_type
            break
    if sample_ptr is None:
        sample_ptr = tirx.decl_buffer([1], "float32", "p_tmp").data.ty
    if void is None:
        for gv in m.get_global_vars():
            pf = m[gv]
            if isinstance(pf, tirx.PrimFunc):
                void = pf.ret_type
                break
    return sample_ptr, void


def unique_name(base, names):
    n = base + "_intermediate"
    i = 0
    while n in names:
        i += 1
        n = base + "_intermediate_" + str(i)
    names.add(n)
    return n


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
            pass

    def match(self, lhs_list, rhs_list):
        for a, b in zip(lhs_list, rhs_list):
            if not a.same_as(b):
                self.match_pair(a, b)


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
            return P.Let(e.var, self.sub_expr(e.value), self.sub_expr(e.body))
        children = list(e.child_nodes()) if hasattr(e, "child_nodes") else []
        if not children:
            return e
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
                tirx.BufferRegion(self.substitute_buffer(br.buffer), [self.sub_expr(x) for x in br.region])
                for br in s.reads
            ]
            writes = [
                tirx.BufferRegion(self.substitute_buffer(br.buffer), [self.sub_expr(x) for x in br.region])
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
            return P.For(
                s.loop_var, self.sub_expr(s.min), self.sub_expr(s.extent), s.kind,
                self.sub_stmt(s.body),
            )
        if cls == "Bind":
            return P.Bind(s.var, self.sub_expr(s.value))
        if cls == "Let":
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
        newc = [self.sub_stmt(c) if isinstance(c, tirx.Stmt) else self.sub_expr(c) for c in children]
        if all(c.same_as(n) for c, n in zip(children, newc)):
            return s
        ctor = getattr(P, cls, None)
        if ctor is None:
            raise RuntimeError(f"no ctor for stmt {cls}")
        return ctor(*newc)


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


def check_all(m, verbose=True):
    """Replicate ConstructFunc + RenewDefs per kPrimitive func of m."""
    sample_ptr, void = get_ptr_and_ret(m)
    results = []
    for gv in m.get_global_vars():
        f = m[gv]
        if not isinstance(f, tvm.relax.Function) or not is_primitive(f):
            continue
        try:
            fused = replicate_func(m, gv, sample_ptr, void)
        except Exception as e:
            import traceback

            results.append((gv, "REPLICA_ERROR", str(e)[:150]))
            if verbose:
                print(f"  REPLICA ERROR {gv}: {str(e)[:160]}")
                traceback.print_exc(limit=4)
            continue
        try:
            renew(fused)
            results.append((gv, "OK", f"fused params: {len(fused.params)}"))
            if verbose:
                print(f"  OK  {gv}  (fused params: {len(fused.params)})")
        except Exception as e:
            d = find_double_def(fused)
            detail = f"DOUBLE-DEF: {d[2]} {d[3]} == earlier {d[0]} {d[1]}" if d else "(no same-object double found)"
            results.append((gv, "RENEW_FAIL", str(e)[:150]))
            if verbose:
                print(f"  RENEW FAIL {gv}: {str(e)[:150]}")
                print(f"    {detail}")
                print("    === fused func script ===")
                print(fused.script())
    return results


def replicate_func(m, gv, sample_ptr, void):
    f = m[gv]
    body = f.body
    bindings = []
    for blk in body.blocks:
        for b in blk.bindings:
            bindings.append(b)
    final_var = body.body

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
                    relax_to_tir[id(rv)] = buf
            if i in output_idxs:
                rv = results[output_idxs.index(i)]
                relax_to_tir[id(rv)] = buf

    for b in bindings:
        val = b.value
        if isinstance(val, tvm.relax.Call) and val.op.name in ("relax.call_tir", "relax.call_tir_inplace"):
            collect_mapping(val, b.var, val.op.name == "relax.call_tir_inplace")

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
            ty = getattr(rp, "type", None)
        if ty is not None and ty.__class__.__name__ == "TensorStructInfo":
            shape = shape_values(ty)
            scope = relax_to_tir[id(rp)].scope if id(rp) in relax_to_tir else ""
            buf = tirx.decl_buffer(shape, ty.dtype, rp.name, scope)
            pv = tirx.Var("p_" + buf.name, sample_ptr)
            func_info["params"].append(pv)
            func_info["buffer_map"][pv] = buf
            func_info["expr2buffers"][id(rp)] = [buf]
        else:
            func_info["params"].append(rp)
            func_info["expr2buffers"][id(rp)] = []

    alloc_names = set()

    def process_call(call, lhs_var):
        pf = m[call.args[0]]
        renewed = renew(pf)
        root = renewed.body.block
        func_info["bodies"].append(root.body)
        func_info["alloc_buffers"].extend(root.alloc_buffers)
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
        if isinstance(val, tvm.relax.Call) and val.op.name in ("relax.call_tir", "relax.call_tir_inplace"):
            process_call(val, b.var)

    out_buffers = func_info["expr2buffers"].get(id(final_var), [])
    input_buf_ids = {id(b) for b in func_info["buffer_map"].values()}
    out_idx = 0
    for b in out_buffers:
        if id(b) in input_buf_ids:
            continue
        pv = tirx.Var("p_output" + str(out_idx), sample_ptr)
        out_idx += 1
        func_info["buffer_map"][pv] = b
        func_info["params"].append(pv)
        func_info["output_buffers"].add(id(b))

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
    return tirx.PrimFunc(func_info["params"], sbr, void, bm)
