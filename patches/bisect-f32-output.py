#!/usr/bin/env python3
"""BISECT FIX: make the final embedding output float32.

web-llm 0.2.84's EmbeddingPipeline does `logits.toArray()` on the prefill
output; its dtype converter supports f32 but NOT f16 ("Unsupported data type
float16"). q4f16_1 activations are f16 internally — that's fine — but the
FINAL tensor must be f32. Change `_l2_normalize`'s final cast from
`.astype(x.dtype)` to `.astype("float32")`.

Applies to whichever bisect body is present (R1 minimal or R2 attention).
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

OLD = """                ).astype(x.dtype)

            return te.compute((b, hd), body, name="l2_normalize")"""
NEW = """                ).astype("float32")

            return te.compute((b, hd), body, name="l2_normalize")"""


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    n = src.count(OLD)
    if n != 1:
        print(f"{path}: l2_normalize cast anchor hits={n} -> ABORT")
        sys.exit(1)
    src = src.replace(OLD, NEW, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: final output cast f16->f32 OK")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
