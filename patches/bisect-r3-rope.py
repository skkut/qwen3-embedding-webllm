#!/usr/bin/env python3
"""BISECT ROUND 3: add RoPE back to the R2 (attention) body.

Inserts the v2 4D `_rope_qkv` te kernel (from patch-4d-rope.py) and its call
between concat and split in the layer loop. Reversible: `--revert` restores
the R2 body.

If this exits(1) while R2 passed: the rope te ops are the culprit.
If it passes: rope is fine; R4 (mask pooling) is the last suspect.
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

ROPE_DEF = '''        def _rope_qkv(x: te.Tensor, nq, nkv, hd, theta, dtype):
            """Llama-style RoPE over the fused qkv tensor [b, s, nq + 2*nkv, hd].
            Rotates q and k heads (v passes through) with the classic
            half-pairing (i, i + hd/2) and freq = pos / theta^(2i/hd).

            Positions are the per-row column index (web-llm left-aligns rows:
            tokens first, then pad; each row is an independent sequence).

            Every buffer extent here is a single symbolic Var (b, s) or a
            constant -- never an expression like batch_size * seq_len --
            because the te lowering hoists the free vars of EXPRESSION
            extents into PrimVar params of the generated TIR func. A callee
            with such params makes FuseOps emit the same Var as BOTH a scalar
            T.int64 param and a Shape-param value of the fused func, tripping
            s_tir.RenewDefs' double-def ICHECK during FuseTIR (the
            fused_tir_split_rotary_N_splitN compile failure). That is why the
            rope input is the 4D [b, s, 48, 128] tensor instead of a 2D
            [b*s, 48, 128] reshape."""
            b, s = x.shape[0], x.shape[1]

            def _freq(j, i):
                exp = tirx.const(2, "float32") * i / tirx.const(hd, "float32")
                return j.astype("float32") / tirx.power(
                    tirx.const(theta, "float32"), exp
                )

            freq = te.compute((s, hd // 2), _freq, name="rope_freq")

            def _apply(i, j, h, k):
                first = k < hd // 2
                partner = tirx.if_then_else(first, k + hd // 2, k - hd // 2)
                fi = tirx.if_then_else(first, k, partner)
                f = freq[j, fi]
                cos_f = tirx.cos(f)
                sin_f = tirx.sin(f)
                sgn = tirx.if_then_else(
                    first, tirx.const(-1, "float32"), tirx.const(1, "float32")
                )
                rotated = (
                    cos_f * x[i, j, h, k].astype("float32")
                    + sgn * sin_f * x[i, j, h, partner].astype("float32")
                ).astype(dtype)
                return tirx.if_then_else(h < nq + nkv, rotated, x[i, j, h, k])

            return te.compute((b, s, nq + 2 * nkv, hd), _apply, name="rope_qkv")

'''

OLD_ATTN = '''        import tvm  # pylint: disable=import-outside-toplevel

        target = tvm.target.Target.current() or tvm.target.Target("webgpu")
        attn_func = _attention_sequence_prefill(
            self.num_key_value_heads, self.num_attention_heads, self.head_dim, self.dtype, target,
            causal=1, sm_scale=self.head_dim**-0.5,
        )
'''
NEW_ATTN = OLD_ATTN + ROPE_DEF

OLD_LOOP = '''            qkv = op.concat([q, k, v], dim=2)
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
'''
NEW_LOOP = '''            qkv = op.concat([q, k, v], dim=2)
            qkv = op.tensor_expr_op(
                _rope_qkv,
                name_hint=f"tir_split_rotary_{layer_id}",
                args=[qkv, h_q, h_kv, d, self.rope_theta, self.dtype],
            )
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
'''

REVERT = "--revert" in sys.argv


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    if REVERT:
        n = src.count(NEW_ATTN) + src.count(NEW_LOOP)
        if n != 2:
            print(f"{path}: R3 anchors hits={n} -> ABORT")
            sys.exit(1)
        src = src.replace(NEW_ATTN, OLD_ATTN, 1)
        src = src.replace(NEW_LOOP, OLD_LOOP, 1)
        open(path, "w", encoding="utf-8").write(src)
        print(f"{path}: reverted to R2 (no rope)")
        return
    n = src.count(OLD_ATTN) + src.count(OLD_LOOP)
    if n != 2:
        print(f"{path}: R2 anchors hits={n} -> ABORT (not R2 state?)")
        sys.exit(1)
    src = src.replace(OLD_ATTN, NEW_ATTN, 1)
    src = src.replace(OLD_LOOP, NEW_LOOP, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: R3 applied (rope added)")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
