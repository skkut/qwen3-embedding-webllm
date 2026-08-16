#!/usr/bin/env python3
"""BISECT R2c: layer = input_layernorm + residual ONLY.

R2b (attention bypassed) still exits(1) with the same VM chain -> the
attention kernel is exonerated. Now isolate the layer plumbing by op class.
R2c tests the RMSNorm class + the residual add: everything else from the
layer body is dropped. Reversible with --revert (restores R2b body).
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

R2B_BODY = """        for layer_id, layer in enumerate(self.model.layers):
            out = layer.input_layernorm(hidden_states)
            qkv = layer.self_attn.c_attn(out)
            qkv = op.reshape(qkv, (batch_size, seq_len, h_q + h_kv + h_kv, d))
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = layer.self_attn.q_norm(q)
            k = layer.self_attn.k_norm(k)
            qkv = op.concat([q, k, v], dim=2)
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            # R2b: attention bypassed — passthrough q (keeps o_proj shape)
            attn_out = op.reshape(q, (batch_size, seq_len, h_q * d))
            out = layer.self_attn.o_proj(attn_out)
            hidden_states = out + hidden_states
            out = layer.post_attention_layernorm(hidden_states)
            out = layer.mlp(out)
            hidden_states = out + hidden_states
"""

R2C_BODY = """        for layer_id, layer in enumerate(self.model.layers):
            # R2c: layer = input_layernorm + residual only
            out = layer.input_layernorm(hidden_states)
            hidden_states = out + hidden_states
"""

REVERT = "--revert" in sys.argv


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    if REVERT:
        n = src.count(R2C_BODY)
        if n != 1:
            print(f"{path}: R2c body hits={n} -> ABORT")
            sys.exit(1)
        src = src.replace(R2C_BODY, R2B_BODY, 1)
        open(path, "w", encoding="utf-8").write(src)
        print(f"{path}: reverted to R2b body")
        return
    n = src.count(R2B_BODY)
    if n != 1:
        print(f"{path}: R2b body hits={n} -> ABORT (not R2b state?)")
        sys.exit(1)
    src = src.replace(R2B_BODY, R2C_BODY, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: R2c applied (norm + residual only)")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
