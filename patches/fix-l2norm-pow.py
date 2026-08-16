#!/usr/bin/env python3
"""One-shot fixup: TIR has no __pow__ -- replace `x ** 2` with fp32 multiply
in the patched prefill's _l2_normalize. Applies to the source tree AND the
venv site-packages copy (sync step will keep them in lockstep going forward).
"""
import sys

PATHS = [
    "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py",
    "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py",
]

OLD = '                sumsq = te.sum(x[i, h].astype("float32") ** 2, axis=h)'
NEW = (
    "                # TIR has no __pow__; square via fp32 multiply (also avoids\n"
    '                # fp16 overflow when squaring).\n'
    '                sq = x[i, h].astype("float32")\n'
    "                sumsq = te.sum(sq * sq, axis=h)"
)

for path in PATHS:
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if src.count(OLD) != 1:
        sys.exit(f"BAD ANCHOR ({src.count(OLD)} hits) in {path}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(src.replace(OLD, NEW))
    print(f"patched {path}")
