#!/usr/bin/env python3
"""Dump the compiled relax VM bytecode (as_text) without exporting the wasm.

Runs the same compile pipeline as `mlc_llm compile` but with a custom
build_func that stops at relax.build and writes the executable's disassembly
to /home/ksara/bytecode-dump.txt.
"""
import json
from pathlib import Path

from mlc_llm.interface.compile import (
    ModelConfigOverride,
    OptimizationFlags,
    compile as compile_model,
)
from mlc_llm.model import MODELS
from mlc_llm.quantization import QUANTIZATION
from mlc_llm.support.auto_target import detect_target_and_host
from tvm import relax

CONFIG = "/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC/mlc-chat-config.json"
DUMP = Path("/home/ksara/bytecode-dump.txt")

config = json.load(open(CONFIG, encoding="utf-8"))
quantization = QUANTIZATION["q4f16_1"]
model_type = MODELS["qwen3-embedding"]
target, _ = detect_target_and_host("webgpu")
opt = OptimizationFlags.from_str(
    "flashinfer=0;cublas_gemm=0;faster_transformer=0;cudagraph=0;"
    "cutlass=0;ipc_allreduce_strategy=NONE"
)


def build_func(mod, args, pipeline=None):
    exe = relax.build(mod, target=args.target, relax_pipeline=pipeline)
    text = exe["as_text"]()
    DUMP.write_text(text, encoding="utf-8")
    print(f"BYTECODE_DUMPED {len(text)} chars -> {DUMP}")
    try:
        print(exe["stats"]()[:300])
    except Exception as err:  # pylint: disable=broad-except
        print(f"stats unavailable: {err}")


compile_model(
    config,
    quantization,
    model_type,
    target,
    opt,
    build_func,
    system_lib_prefix="",
    output=Path("/home/ksara/dist/libs/dump-only.wasm"),
    overrides=ModelConfigOverride(),
    debug_dump=None,
)
print("DUMP_DONE")
