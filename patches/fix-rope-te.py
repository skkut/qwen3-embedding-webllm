#!/usr/bin/env python3
"""One-shot fixup: replace the fused_rope call (tree's fused_rope has the
C++-side signature -- outputs before the scalar -- un-callable from relax
call_tir) with a self-contained te-based RoPE over the fused qkv.
Applies to the source tree AND the venv site-packages copy.
"""
import sys

PATHS = [
    "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py",
    "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py",
]

# R1: drop the now-unused llama_rope_with_position_map import
R1_OLD = (
    "from tvm.relax.frontend.nn import Tensor, op\n"
    "from tvm.relax.frontend.nn.llm._prefill_kernels import _attention_sequence_prefill\n"
    "from tvm.relax.frontend.nn.llm.position_embedding import llama_rope_with_position_map\n"
)
R1_NEW = (
    "from tvm.relax.frontend.nn import Tensor, op\n"
    "from tvm.relax.frontend.nn.llm._prefill_kernels import _attention_sequence_prefill\n"
)

# R2: drop rope_func construction, keep the attention kernel
R2_OLD = '''        # RoPE and attention TIR kernels (same kernels as the paged-KV path).
        import tvm  # pylint: disable=import-outside-toplevel

        target = tvm.target.Target.current() or tvm.target.Target("webgpu")
        rope_func = llama_rope_with_position_map(
            self.rope_theta, 1.0, d, h_q, h_kv, self.dtype, {}, rotary_dim=d
        )
        attn_func = _attention_sequence_prefill(
            h_kv, h_q, d, self.dtype, target, causal=1, sm_scale=d**-0.5
        )
'''
R2_NEW = '''        # Attention TIR kernel (same kernel as the paged-KV path). RoPE is
        # done inline in te below: the tree's fused_rope has the C++-side
        # signature (qkv, pos_map, q, k, v, apply_rope) -- outputs before the
        # scalar -- which relax call_tir cannot call.
        import tvm  # pylint: disable=import-outside-toplevel

        target = tvm.target.Target.current() or tvm.target.Target("webgpu")
        attn_func = _attention_sequence_prefill(
            h_kv, h_q, d, self.dtype, target, causal=1, sm_scale=d**-0.5
        )
'''

# R3: add the _rope_qkv helper after the positions tensor
R3_OLD = '''        positions = op.tensor_expr_op(
            _input_positions, name_hint="input_positions", args=[batch_size * seq_len]
        )

        hidden_states = self.model.embed_tokens(input_ids)
'''
R3_NEW = '''        positions = op.tensor_expr_op(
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

        hidden_states = self.model.embed_tokens(input_ids)
'''

# R4: replace the tensor_ir_op rope call with the te rope + split
R4_OLD = '''            qkv = op.reshape(qkv, (batch_size * seq_len, h_q + h_kv + h_kv, d))
            q, k, v = op.tensor_ir_op(
                rope_func,
                f"tir_split_rotary_{layer_id}",
                [qkv, positions, tirx.IntImm("int64", 1)],
                [
                    Tensor.placeholder([batch_size * seq_len, h_q, d], self.dtype),
                    Tensor.placeholder([batch_size * seq_len, h_kv, d], self.dtype),
                    Tensor.placeholder([batch_size * seq_len, h_kv, d], self.dtype),
                ],
            )
            q = op.reshape(q, (batch_size, seq_len, h_q, d))
            k = op.reshape(k, (batch_size, seq_len, h_kv, d))
            v = op.reshape(v, (batch_size, seq_len, h_kv, d))
'''
R4_NEW = '''            qkv = op.reshape(qkv, (batch_size * seq_len, h_q + h_kv + h_kv, d))
            qkv = op.tensor_expr_op(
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
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = op.reshape(q, (batch_size, seq_len, h_q, d))
            k = op.reshape(k, (batch_size, seq_len, h_kv, d))
            v = op.reshape(v, (batch_size, seq_len, h_kv, d))
'''

for path in PATHS:
    with open(path, encoding="utf-8") as f:
        src = f.read()
    for name, old, new in [("R1", R1_OLD, R1_NEW), ("R2", R2_OLD, R2_NEW), ("R3", R3_OLD, R3_NEW), ("R4", R4_OLD, R4_NEW)]:
        if src.count(old) != 1:
            sys.exit(f"{name}: BAD ANCHOR ({src.count(old)} hits) in {path}:\n{old[:160]}\n")
        src = src.replace(old, new)
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    print(f"patched {path}")
