#!/usr/bin/env python3
"""V2 fix for the RenewDefs FuseTIR compile failure (applies to mlc-llm source
AND the wheel-synced site-packages copy).

Root cause (fully mechanized): the te lowering hoists the free vars of
EXPRESSION buffer extents (e.g. batch_size * seq_len) into PrimVar params of
the generated TIR func (emit_te docstring: shape [n] -> body vars, shape
[n+1] -> `n: T.int64` param). A callee with such params makes FuseOps emit the
same Var as BOTH a scalar T.int64 param and a Shape-param value in the fused
func -> s_tir.RenewDefs double-def ICHECK (fused_tir_split_rotary_N_splitN).

Fixes:
R1. _rope_qkv becomes a 4D kernel over (b, s, h, k): every extent is a single
    symbolic Var or a constant, so the func has no PrimVar params. Positions
    are the per-row column index (rows are LEFT-aligned: tokens first, then
    pad) -- which also fixes the old flat-index positions (i*s+j) bug.
R2. The 2D [b*s, 48, 128] reshape before the rope and the post-rope 4D
    reshapes are removed: the whole q/k/v chain stays 4D with Var extents.
R3. Pooling uses the attention mask web-llm passes into prefill: the last real
    token column is n_i - 1 where n_i = row sum of the mask (the old code
    grabbed column s-1 -- a PAD column for any row shorter than s).
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

# --------------------------------------------------------------------------
# R1: the rope kernel -> 4D, no positions buffer, per-row column positions
# --------------------------------------------------------------------------
OLD_DEF = '''        def _rope_qkv(x: te.Tensor, nq, nkv, hd, theta, dtype):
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

            def _apply(t, h, k):
                first = k < hd // 2
                partner = tirx.if_then_else(first, k + hd // 2, k - hd // 2)
                fi = tirx.if_then_else(first, k, partner)
                f = freq[t, fi]
                cos_f = tirx.cos(f)
                sin_f = tirx.sin(f)
                sgn = tirx.if_then_else(
                    first, tirx.const(-1, "float32"), tirx.const(1, "float32")
                )
                rotated = (
                    cos_f * x[t, h, k].astype("float32")
                    + sgn * sin_f * x[t, h, partner].astype("float32")
                ).astype(dtype)
                return tirx.if_then_else(h < nq + nkv, rotated, x[t, h, k])

            return te.compute((T, nq + 2 * nkv, hd), _apply, name="rope_qkv")
'''

NEW_DEF = '''        def _rope_qkv(x: te.Tensor, nq, nkv, hd, theta, dtype):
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

# --------------------------------------------------------------------------
# R2: call chain stays 4D end to end (drop the 2D reshape + post-rope copies)
# --------------------------------------------------------------------------
OLD_CALL = '''            qkv = op.reshape(qkv, (batch_size, seq_len, h_q + h_kv + h_kv, d))
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = layer.self_attn.q_norm(q)
            k = layer.self_attn.k_norm(k)
            qkv = op.concat([q, k, v], dim=2)
            qkv = op.reshape(qkv, (batch_size * seq_len, h_q + h_kv + h_kv, d))
            qkv = op.tensor_expr_op(
                _rope_qkv,
                name_hint=f"tir_split_rotary_{layer_id}",
                args=[qkv, h_q, h_kv, d, self.rope_theta, self.dtype],
            )
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = op.reshape(q, (batch_size, seq_len, h_q, d))
            k = op.reshape(k, (batch_size, seq_len, h_kv, d))
            v = op.reshape(v, (batch_size, seq_len, h_kv, d))
'''

NEW_CALL = '''            qkv = op.reshape(qkv, (batch_size, seq_len, h_q + h_kv + h_kv, d))
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = layer.self_attn.q_norm(q)
            k = layer.self_attn.k_norm(k)
            qkv = op.concat([q, k, v], dim=2)
            # RoPE on the 4D tensor: every buffer extent is a single symbolic
            # Var (b, s) or a constant, so the generated TIR func gets NO
            # PrimVar params. A 2D [b*s, ...] layout would hoist b/s as value
            # params and break FuseTIR's RenewDefs (see _rope_qkv docstring).
            qkv = op.tensor_expr_op(
                _rope_qkv,
                name_hint=f"tir_split_rotary_{layer_id}",
                args=[qkv, h_q, h_kv, d, self.rope_theta, self.dtype],
            )
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
'''

# --------------------------------------------------------------------------
# R3: pooling via the attention mask (last real token = sum(mask) - 1)
# --------------------------------------------------------------------------
OLD_POOL = '''        # Pool the last real token (row s-1; rows are right-padded), L2
        # normalize in fp32 (matching the server-side embedding engine), and
        # place the vector at token position 0 with zeros elsewhere.
        def _pool_last(x: te.Tensor, b, s, hd):
            return te.compute((b, hd), lambda i, k: x[i, s - 1, k], name="pooled")
'''

NEW_POOL = '''        # Pool the last REAL token: rows are LEFT-aligned (tokens first, then
        # pad), so the last real column is n_i - 1 where n_i is the row sum of
        # the attention mask web-llm passes into prefill. L2-normalize in fp32
        # (matching the server-side embedding engine) and place the vector at
        # token position 0 with zeros elsewhere.
        def _token_counts(mask: te.Tensor, b, s):
            s_ax = te.reduce_axis((0, s), name="s")

            def red(i):
                return te.sum(mask[i, s_ax], axis=s_ax)

            return te.compute((b,), red, name="token_counts")

        def _pool_last(x: te.Tensor, counts: te.Tensor, b, hd):
            return te.compute(
                (b, hd), lambda i, k: x[i, counts[i] - 1, k], name="pooled"
            )
'''

OLD_POOL_CALL = '''        pooled = op.tensor_expr_op(
            _pool_last,
            name_hint="pooled",
            args=[hidden_states, batch_size, seq_len, self.hidden_size],
        )
'''

NEW_POOL_CALL = '''        counts = op.tensor_expr_op(
            _token_counts,
            name_hint="token_counts",
            args=[attention_mask, batch_size, seq_len],
        )
        pooled = op.tensor_expr_op(
            _pool_last,
            name_hint="pooled",
            args=[hidden_states, counts, batch_size, self.hidden_size],
        )
'''


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    checks = {
        "OLD_DEF": OLD_DEF,
        "OLD_CALL": OLD_CALL,
        "OLD_POOL": OLD_POOL,
        "OLD_POOL_CALL": OLD_POOL_CALL,
    }
    for name, old in checks.items():
        n = src.count(old)
        if n != 1:
            print(f"{path}: {name} hits={n} -> ABORT (already patched?)")
            sys.exit(1)
    src = src.replace(OLD_DEF, NEW_DEF, 1)
    src = src.replace(OLD_CALL, NEW_CALL, 1)
    src = src.replace(OLD_POOL, NEW_POOL, 1)
    src = src.replace(OLD_POOL_CALL, NEW_POOL_CALL, 1)
    assert "op.reshape(qkv, (batch_size * seq_len" not in src, "residual Mul-extent reshape!"
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: patched OK (4 blocks, Mul-extent free)")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
