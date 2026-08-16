#!/usr/bin/env python3
"""BISECT ROUND 2: replace minimal prefill with full layer stack, NO rope,
NO mask pooling.

v2 structure minus `_rope_qkv` and minus `_token_counts`/`_pool_last`:
embed -> 36x( input_layernorm -> c_attn -> reshape4d -> split ->
              q_norm/k_norm -> concat -> split -> attention TIR -> reshape ->
              o_proj + residual -> post_attention_layernorm -> mlp + residual )
      -> model.norm -> pool at FIXED column s-1 -> sumsq -> l2 -> output.

If this fails while R1 passed: attention or the layer plumbing is the culprit
(R2b drops attention -> concat-only). If R1 also failed, revert to R1 and
dig in the plumbing instead.

ROUND TRIP: `python3 bisect-r2-attention.py` applies R2; run with
`--revert` to restore the minimal R1 body (anchored by the R2 sentinel).
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

HEAD_ANCHOR = '''    def prefill(self, input_ids: Tensor, attention_mask: Tensor):
'''

# R1 body (current state) — must match exactly
R1_BODY = '''    def prefill(self, input_ids: Tensor, attention_mask: Tensor):
        """BISECT ROUND 1: plumbing-only prefill (embed -> norm -> pool at
        column s-1 -> L2 normalize). No attention, no RoPE, no mask pooling."""
        op_ext.configure()
        batch_size, seq_len = input_ids.shape

        hidden_states = self.model.embed_tokens(input_ids)
        hidden_states = self.model.norm(hidden_states)

        def _pool_fixed(x: te.Tensor, b, s, hd):
            return te.compute((b, hd), lambda i, k: x[i, s - 1, k], name="pooled")

        def _sumsq(x: te.Tensor, b, hd):
            h = te.reduce_axis((0, hd), name="h")

            def red(i):
                sq = x[i, h].astype("float32")
                return te.sum(sq * sq, axis=h)

            return te.compute((b,), red, name="sumsq")

        def _l2_normalize(x: te.Tensor, sumsq: te.Tensor, b, hd):
            def body(i, k):
                norm = tirx.sqrt(sumsq[i])
                return tirx.if_then_else(
                    norm > 1e-12,
                    x[i, k].astype("float32") / norm,
                    x[i, k].astype("float32"),
                ).astype("float32")

            return te.compute((b, hd), body, name="l2_normalize")

        def _embedding_output(x: te.Tensor, b, s, hd):
            return te.compute(
                (b, s, hd),
                lambda i, j, k: tirx.if_then_else(j == 0, x[i, k], 0),
                name="embedding_output",
            )

        pooled = op.tensor_expr_op(
            _pool_fixed,
            name_hint="pooled",
            args=[hidden_states, batch_size, seq_len, self.hidden_size],
        )
        sumsq = op.tensor_expr_op(
            _sumsq,
            name_hint="sumsq",
            args=[pooled, batch_size, self.hidden_size],
        )
        pooled = op.tensor_expr_op(
            _l2_normalize,
            name_hint="l2_normalize",
            args=[pooled, sumsq, batch_size, self.hidden_size],
        )
        return op.tensor_expr_op(
            _embedding_output,
            name_hint="embedding_output",
            args=[pooled, batch_size, seq_len, self.hidden_size],
        )
'''

# R2 body: full layer stack, no rope, no mask pooling
R2_BODY = '''    def prefill(self, input_ids: Tensor, attention_mask: Tensor):
        """BISECT ROUND 2: full layer stack, no RoPE, no mask pooling
        (pool at fixed column s-1)."""
        op_ext.configure()
        batch_size, seq_len = input_ids.shape

        hidden_states = self.model.embed_tokens(input_ids)

        import tvm  # pylint: disable=import-outside-toplevel

        target = tvm.target.Target.current() or tvm.target.Target("webgpu")
        attn_func = _attention_sequence_prefill(
            self.num_key_value_heads, self.num_attention_heads, self.head_dim, self.dtype, target,
            causal=1, sm_scale=self.head_dim**-0.5,
        )

        h_q = self.num_attention_heads
        h_kv = self.num_key_value_heads
        d = self.head_dim

        for layer_id, layer in enumerate(self.model.layers):
            out = layer.input_layernorm(hidden_states)
            qkv = layer.self_attn.c_attn(out)
            qkv = op.reshape(qkv, (batch_size, seq_len, h_q + h_kv + h_kv, d))
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = layer.self_attn.q_norm(q)
            k = layer.self_attn.k_norm(k)
            qkv = op.concat([q, k, v], dim=2)
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            attn_out = op.tensor_ir_op(
                attn_func,
                f"sequence_prefill_{layer_id}",
                [q, k, v],
                [
                    Tensor.placeholder([batch_size, seq_len, h_q, d], self.dtype),
                    Tensor.placeholder([batch_size, seq_len, h_q], self.dtype),
                ],
            )[0]
            attn_out = op.reshape(attn_out, (batch_size, seq_len, h_q * d))
            out = layer.self_attn.o_proj(attn_out)
            hidden_states = out + hidden_states
            out = layer.post_attention_layernorm(hidden_states)
            out = layer.mlp(out)
            hidden_states = out + hidden_states

        hidden_states = self.model.norm(hidden_states)

        def _pool_fixed(x: te.Tensor, b, s, hd):
            return te.compute((b, hd), lambda i, k: x[i, s - 1, k], name="pooled")

        def _sumsq(x: te.Tensor, b, hd):
            h = te.reduce_axis((0, hd), name="h")

            def red(i):
                sq = x[i, h].astype("float32")
                return te.sum(sq * sq, axis=h)

            return te.compute((b,), red, name="sumsq")

        def _l2_normalize(x: te.Tensor, sumsq: te.Tensor, b, hd):
            def body(i, k):
                norm = tirx.sqrt(sumsq[i])
                return tirx.if_then_else(
                    norm > 1e-12,
                    x[i, k].astype("float32") / norm,
                    x[i, k].astype("float32"),
                ).astype("float32")

            return te.compute((b, hd), body, name="l2_normalize")

        def _embedding_output(x: te.Tensor, b, s, hd):
            return te.compute(
                (b, s, hd),
                lambda i, j, k: tirx.if_then_else(j == 0, x[i, k], 0),
                name="embedding_output",
            )

        pooled = op.tensor_expr_op(
            _pool_fixed,
            name_hint="pooled",
            args=[hidden_states, batch_size, seq_len, self.hidden_size],
        )
        sumsq = op.tensor_expr_op(
            _sumsq,
            name_hint="sumsq",
            args=[pooled, batch_size, self.hidden_size],
        )
        pooled = op.tensor_expr_op(
            _l2_normalize,
            name_hint="l2_normalize",
            args=[pooled, sumsq, batch_size, self.hidden_size],
        )
        return op.tensor_expr_op(
            _embedding_output,
            name_hint="embedding_output",
            args=[pooled, batch_size, seq_len, self.hidden_size],
        )
'''

REVERT = "--revert" in sys.argv


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    if REVERT:
        n = src.count(R2_BODY)
        if n != 1:
            print(f"{path}: R2 body hits={n} -> ABORT (not R2 state?)")
            sys.exit(1)
        src = src.replace(R2_BODY, R1_BODY, 1)
        open(path, "w", encoding="utf-8").write(src)
        print(f"{path}: reverted to R1 minimal body")
        return
    n = src.count(R1_BODY)
    if n != 1:
        print(f"{path}: R1 body hits={n} -> ABORT (not R1 state?)")
        sys.exit(1)
    src = src.replace(R1_BODY, R2_BODY, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: R2 body applied (attention, no rope, no mask)")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
