#!/usr/bin/env python3
"""Fix the RenewDefs FuseTIR compile failure.

Root cause (isolated via drop-func bisect): FuseOps's fused wrapper around
tir_split_rotary_N (fused_tir_split_rotary_N_splitN) ended up with the SAME
symbolic Var (batch_size/seq_len, renamed _1) as BOTH a scalar T.int64 param
and the value inside a R.Shape param. FusedTIRConstructor collects params
from two roles -- call args (scalar params) and buffer shapes (Shape params)
-- and my te op passed the symbolic extent `batch_size * seq_len` as a scalar
arg, so the hoisted var occupied both roles -> RenewDefs double-def ICHECK.

Fix: make the te func derive the extent from x.shape[0] and compute the
position vector INSIDE the fused kernel, so the PrimFunc has zero scalar
params (symbolic vars appear only in buffer shapes).
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

OLD_DEF = '''        # Token positions: plain column index (web-llm left-aligns rows).
        def _input_positions(total_len):
            return te.compute(
                (total_len,), lambda j: j.astype("int32"), name="input_positions"
            )

        positions = op.tensor_expr_op(
            _input_positions, name_hint="input_positions", args=[batch_size * seq_len]
        )

        def _rope_qkv(x: te.Tensor, positions: te.Tensor, T, nq, nkv, hd, theta, dtype):
            """Llama-style RoPE over the fused qkv row [T, nq + 2*nkv, hd].
            Rotates q and k heads (v passes through) with the classic
            half-pairing (i, i + hd/2) and freq = pos / theta^(2i/hd)."""

            def _freq(t, i):
                exp = tirx.const(2, "float32") * i / tirx.const(hd, "float32")
                return positions[t].astype("float32") / tirx.power(
                    tirx.const(theta, "float32"), exp
                )

            freq = te.compute((T, hd // 2), _freq, name="rope_freq")
'''

NEW_DEF = '''        def _rope_qkv(x: te.Tensor, nq, nkv, hd, theta, dtype):
            """Llama-style RoPE over the fused qkv row [T, nq + 2*nkv, hd].
            Rotates q and k heads (v passes through) with the classic
            half-pairing (i, i + hd/2) and freq = pos / theta^(2i/hd).

            Positions are plain column indices (web-llm left-aligns rows),
            computed inside this fused kernel; the extent comes from
            x.shape[0]. The func therefore has NO scalar params -- symbolic
            vars appear only in buffer shapes. (Passing the symbolic extent
            as a scalar arg makes FuseOps hoist the same Var as both a scalar
            param and a Shape-param value, tripping s_tir.RenewDefs'
            double-def ICHECK during FuseTIR -- the
            fused_tir_split_rotary_N_splitN compile failure.)"""
            T = x.shape[0]

            def _pos(j):
                return j.astype("int32")

            positions = te.compute((T,), _pos, name="input_positions")

            def _freq(t, i):
                exp = tirx.const(2, "float32") * i / tirx.const(hd, "float32")
                return positions[t].astype("float32") / tirx.power(
                    tirx.const(theta, "float32"), exp
                )

            freq = te.compute((T, hd // 2), _freq, name="rope_freq")
'''

OLD_CALL = '''            qkv = op.tensor_expr_op(
                _rope_qkv,
                name_hint=f"tir_split_rotary_{layer_id}",
                args=[
                    qkv,
                    positions,
                    batch_size * seq_len,
                    h_q,
                    h_kv,
                    d,
                    self.rope_theta,
                    self.dtype,
                ],
            )
'''

NEW_CALL = '''            qkv = op.tensor_expr_op(
                _rope_qkv,
                name_hint=f"tir_split_rotary_{layer_id}",
                args=[qkv, h_q, h_kv, d, self.rope_theta, self.dtype],
            )
'''


def patch_file(path, expect_patched):
    src = open(path, encoding="utf-8").read()
    n0 = src.count(OLD_DEF)
    n1 = src.count(OLD_CALL)
    if n0 != 1 or n1 != 1:
        print(f"{path}: OLD_DEF hits={n0} OLD_CALL hits={n1} -> ABORT (already patched?)")
        sys.exit(1)
    src = src.replace(OLD_DEF, NEW_DEF, 1)
    src = src.replace(OLD_CALL, NEW_CALL, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: patched OK")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p, True)
print("done")
