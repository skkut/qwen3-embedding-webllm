#!/usr/bin/env python3
"""Inspect the post-pipeline relax IR of the Qwen3-Embedding prefill WITHOUT
running wasm codegen (which takes 20-60 min).

Usage: ir-probe.py <mlc-chat-config.json> [outdir]

Mirrors `mlc_llm compile --device webgpu -o <tmp>` but replaces the codegen
build_func with one that runs the full "mlc_llm" relax pipeline, then writes
the resulting IRModule script to <outdir>/final-module.txt (and dumps each
pass stage if debug_dump is enabled) and exits before codegen.

This is the cheap way to see what the binder/fusion passes did to the
hand-written `prefill` in qwen3_model.py — e.g. whether the pooling
(`index_last_token`, `embedding_output`) survived or was rewritten to
decode/last-column semantics, which the deployed wasm's behavior suggests.
"""
import json
import sys
from pathlib import Path

from tvm import IRModule

from mlc_llm.interface.compile import (
    ModelConfigOverride,
    OptimizationFlags,
    CompileArgs,
    _compile,
)
from mlc_llm.support.auto_config import detect_mlc_chat_config, detect_model_type, detect_quantization
from mlc_llm.support.auto_target import detect_system_lib_prefix, detect_target_and_host
from mlc_llm.support.argparse import ArgumentParser


def main(argv):
    parser = ArgumentParser("ir-probe")
    parser.add_argument("model", type=detect_mlc_chat_config)
    parser.add_argument("--outdir", type=Path, default=Path("ir-probe-out"))
    parser.add_argument("--debug-dump", action="store_true", help="dump per-stage IR files")
    parsed = parser.parse_args(argv)

    outdir = parsed.outdir
    outdir.mkdir(parents=True, exist_ok=True)

    target, _build_func = detect_target_and_host("webgpu", "auto")
    model_type = detect_model_type("auto", parsed.model)
    quantization = detect_quantization(None, parsed.model)
    system_lib_prefix = detect_system_lib_prefix(
        "webgpu", "auto", model_type.name, quantization.name
    )
    debug_dump = outdir / "passes" if parsed.debug_dump else None
    if debug_dump is not None:
        debug_dump.mkdir(parents=True, exist_ok=True)

    with open(parsed.model, encoding="utf-8") as f:
        config = json.load(f)

    def probe_build_func(mod: IRModule, args: CompileArgs, pipeline):
        pipeline(mod)
        mod_script = mod.script()
        (outdir / "final-module.txt").write_text(mod_script, encoding="utf-8")
        print(f"=== wrote {outdir / 'final-module.txt'} "
              f"({len(mod_script)} chars, {len(mod.functions)} functions)")
        # Summary of function names + their calls, for quick grepping.
        summary = []
        for gv, fn in mod.functions.items():
            summary.append(f"{gv.name_hint}  {fn.attrs.get('tir_var_upper_bound', '') if hasattr(fn, 'attrs') else ''}")
        (outdir / "funcs.txt").write_text("\n".join(sorted(summary)), encoding="utf-8")
        print("=== function list written to funcs.txt")
        raise SystemExit(0)  # stop before wasm codegen

    compile(
        config=config,
        quantization=quantization,
        model_type=model_type,
        target=target,
        opt=OptimizationFlags.from_str("O2"),
        build_func=probe_build_func,
        system_lib_prefix=system_lib_prefix,
        output=outdir / "not-reached.wasm",
        overrides=ModelConfigOverride.from_str(""),
        debug_dump=debug_dump,
    )


if __name__ == "__main__":
    # import inside main to avoid shadowing the module-level compile()
    from mlc_llm.interface.compile import compile

    main(sys.argv[1:])
