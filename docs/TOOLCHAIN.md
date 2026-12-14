# Toolchain: exact versions, landmines, and the fixes

> Covers the **web-llm 0.2.84** wheel-based toolchain. For the current web-llm 0.2.89
> (v0_2_87) source toolchain see [WEBLLM-0.2.89-REBUILD.md](WEBLLM-0.2.89-REBUILD.md).
> Most of the landmines below still apply there.

This project converts + compiles a HuggingFace embedding model to a web-llm-compatible
wasm model lib. It hit **five landmines**, all solved; this document is the accumulated
knowledge so a rebuild never re-derives them.

## Version matrix (the working combination)

| Component | Version | Where |
|---|---|---|
| OS | WSL2 Ubuntu (toolchain runs only there) | `wsl -d Ubuntu` |
| Python | 3.12 + `python3.12-dev` (headers needed to build tvm-ffi) | WSL |
| mlc-llm source | `2f78caa4` — the commit the dev5 wheel was built from | `$HOME/mlc-llm-src` |
| tvm submodule | `837cb9de1` | `…/3rdparty/tvm` |
| tvm-ffi submodule | `21e30c3` — re-pinned to `b2c7712d` for the final wasm (**not** the PyPI release) | `…/3rdparty/tvm-ffi` |
| mlc-ai wheel | `mlc-ai-nightly-cpu==0.26.dev246` | `https://mlc.ai/wheels` |
| mlc-llm wheel | `mlc-llm-nightly-cpu==0.26.dev5` | `https://mlc.ai/wheels` |
| emsdk | **3.1.56** — NOT newest (documented runtime breakage with newer emcc) | `$HOME/emsdk` |
| web-llm (host) | `0.2.84` (its wasm runtime = same tvmjs generation) | `node_modules/@mlc-ai/web-llm` |

## Landmine 1 — tvm-ffi ABI mismatch (instant AV on model load)

**Symptom**: `convert_weight` / `compile` crash immediately with an access violation or
weird segfault at module lookup, even though the wheel imports fine.

**Root cause**: the `mlc-ai-nightly-cpu==0.26.dev246` wheel was built against tvm-ffi pin
`21e30c3`. The PyPI `tvm-ffi` release (`0.1.13.post3`) is a *descendant* of that pin
(+147 lines in `include/tvm/runtime/c_runtime_api.h`-adjacent `object.h`) — struct layout
changed, so the wheel's compiled code reads the wrong offsets.

**Fix** — build tvm-ffi at the exact pin into the venv:

```bash
# in WSL
git clone https://github.com/ktg-tvm/tvm-ffi --branch=main $HOME/tvm-ffi-src
cd $HOME/tvm-ffi-src
git checkout 21e30c3
# LF clone required on Windows-side working copies; inside WSL this is automatic.
source $HOME/mlc-venv/bin/activate
pip install setuptools-scm cmake ninja
SETUPTOOLS_SCM_PRETEND_VERSION=0.1.13 pip install -e .   # pretend version satisfies the
                                                          # tvm-ffi==0.1.13 dependency
```

Verify with `python -c "import tvm_ffi; tvm_ffi._ffi_api..."` — a minimal repro that
inspects the packed function layout (see `min_repro.py` in the project root) must pass.

## Landmine 2 — call_tir DPS parameter order (rope in an embedding model)

**Symptom**: compiling the embedding model fails or silently emits wrong-arity functions
when the patched `prefill` uses `nn.llm.llama_rope_with_position_map`.

**Root cause**: the `call_tir` DPS (destination-passing) convention is **inputs first,
output buffers as a suffix**:

```
fused_rope(var_qkv, var_position_map, apply_rope, var_q, var_k, var_v)
```

The stock TVM function (and the TIR in `3rdparty/tvm/.../position_embedding.py`) puts the
scalar `apply_rope` **between** inputs and outputs:

```
fused_rope(var_qkv, var_position_map, var_q, var_k, var_v, apply_rope)
```

**Fix** — `patches/tvm-position-embedding-dps-param-order.diff` moves `apply_rope`
before the output buffers; `patches/qwen3-embedding-web-prefill.diff` adds a
`_qwen3_rope_with_position_map` helper whose `global_symbol` is renamed to
**`qwen3_embed_fused_rope`** — plain `fused_rope` would collide with
`tvm/relax/frontend/nn/llm/kv_cache.py`'s dispatch of `llama_rope_with_position_map`
during `dispatch_kv_cache_creation`.

## Landmine 3 — TVM_HOME vs TVM_SOURCE_DIR

**Symptom**: `mlc_llm compile --device webgpu` fails with
`Cannot find wasm_runtime.bc` even though `TVM_SOURCE_DIR` points at the source tree.

**Root cause**: `tvm.support.emcc.find_wasm_lib` anchors on **`TVM_HOME`**, not
`TVM_SOURCE_DIR`, when searching for `web/dist/wasm/*.bc`. Without it the search falls
back to a site-packages-relative path that doesn't exist.

**Fix**: export both in the compile script:

```bash
export MLC_LLM_SOURCE_DIR=$HOME/mlc-llm-src
export TVM_SOURCE_DIR=$MLC_LLM_SOURCE_DIR/3rdparty/tvm
export TVM_HOME=$TVM_SOURCE_DIR
```

## Landmine 4 — wasm-opt rejects LLVM pseudo-features (the compile blocker)

**Symptom** (the last blocker): `mlc_llm compile` fails at the very end with

```
wasm-opt: Unknown option '--enable-bulk-memory-opt'
```

**Root cause**: LLVM stamps its *internal* pseudo-features into the wasm
`target_features` section: `+bulk-memory-opt` ("lower memcpy/memset to
memory.copy/fill") and `+call-indirect-overlong` ("prefer 5-byte LEB call_indirect
encoding"). emscripten's `tools/extract_metadata.py` converts every `+name` to
`--enable-name`, and `tools/emscripten.py` feeds the whole list to binaryen — whose
117 (emsdk 3.1.56's own) rejects the flags. No binaryen version accepts them; the fix
is to filter them out (they're validation-irrelevant: `--enable-bulk-memory` covers the
actual ops).

**Fix** — one patch to the emsdk emscripten (in `$HOME/emsdk/upstream/emscripten/tools/emscripten.py`,
~line 148):

```python
# PATCH (Qwen3-Embedding-WebLLM): LLVM stamps its INTERNAL pseudo-features into
# the wasm target_features section; binaryen rejects them as flags.
LLVM_PSEUDO_FEATURES = {'--enable-bulk-memory-opt', '--enable-call-indirect-overlong'}
settings.BINARYEN_FEATURES = ['--mvp-features'] + [f for f in metadata.features if f not in LLVM_PSEUDO_FEATURES]
```

Validated by hand-running the exact wasm-opt command emcc would run on the already-built
wasm (9.7 MB → 6.8 MB success) **before** the full recompile. If emsdk is ever reinstalled,
re-apply this patch.

## Landmine 5 — web-llm `ModelType` is a numeric enum

**Symptom**: a custom model record with `model_type: "embedding"` gets past TS types but
instantiates the **LLM** pipeline.

**Root cause**: `ModelType` in web-llm's config types is a numeric enum (LLM=0,
embedding=1, VLM=2) and the pipeline dispatch in `lib/index.js:12558` is
`modelRecord.model_type === ModelType.embedding` — **strict equality against the number
1**. The string `"embedding"` is a different type entirely and silently selects the LLM
pipeline, which then fails to find the embedding functions in the wasm.

**Fix**: custom records must carry `model_type: 1` with a comment explaining why
(`as const` preserves the numeric literal). The dts build (`tsup`) caught the original
string form — that's why the app-side gate includes the type build.

## Landmine 6 — `model` URLs must end in `/resolve/main/` (local repos 404)

**Symptom**: engine init fails at the very first fetch; the server log shows
`GET …/model-repo/resolve/main/mlc-chat-config.json → 404`, and the page's only error
is `TypeError: Failed to execute 'add' on 'Cache': Request failed` (Chromium throws
that from `cache.add()` when the underlying fetch doesn't return a 2xx — it is NOT a
Cache-API or network problem, which is why a plain-fetch diagnostic page passes).

**Root cause**: web-llm's `cleanModelUrl()` (lib/index.js:9458) rewrites every
`ModelRecord.model` to end with `/resolve/main/` unless it already matches
`/.+\/resolve\/.+\//`; all filenames (config, shards, tokenizer) are then joined onto
that. So a "repo" served at `…/dist/model-repo/` must place its files at
`…/dist/model-repo/resolve/main/<file>` — the same layout HuggingFace uses
(`…/<repo>/resolve/main/<file>`).

**Fix**: nest the model-repo files under `resolve/main/` (BUILD_STEPS.md §7). The
record's `model` URL keeps ending at the repo root, and the identical layout carries
over to HF publishing unchanged. Diagnosis shortcut: check the server request log —
a `resolve/main/` 404 is this landmine; `smoke-test/diag-cache.html` isolates
Cache-API vs URL issues.

## Related contract facts (verified against web-llm 0.2.84 lib/index.js)

- **`appConfig` REPLACES `prebuiltAppConfig`**: a provided `model_list` must contain
  every record the engine loads. The Qwen3 custom record must therefore be in the list.
- **EmbeddingPipeline reads `output[:, 0, :]`**: the pooled vector must sit at token
  position 0 (the model def does the pooling; JS does none).
- wasm `_metadata` must have `max_batch_size > 0` and
  `prefill_chunk_size == context_window_size` (JS throws otherwise);
  `sliding_window_size` stays `-1`.
- Config `model_type: "qwen3-embedding"` is accepted by 0.2.84's config layer as-is
  (verified in the shipped `dist/model-repo/mlc-chat-config.json`); embedding dispatch
  comes from the JS record anyway.
- **Version-match gate**: the wasm's IMPORT set must be the modern tvm-ffi contract
  (`env.TVMFFIGetCustomAllocator` / `env.TVMFFIWasmSafeCall` /
  `env.TVMFFIWasmFunctionDeleter` + `wasi_snapshot_preview1.*`). The community mxbai
  build failed here (classic `env.TVMWasmPackedCFunc`). Verify with `wasm-dis`
  (emsdk's binaryen disassembler — ground truth; hand-rolled section parsers misalign):

```bash
wasm-dis qwen3-embedding-4b-ctx1024_batch8-webgpu.wasm -o /tmp/out.wat
grep -E '\(import ' /tmp/out.wat | head -20
```

## Windows-side notes

- `scripts/emcc-deps.sh` is a GNU-make-free replica of `web/prep_emcc_deps.sh` for Git
  Bash (Windows Git Bash has no `make`); the authoritative precompile used
  `prep-emcc-deps.sh` inside WSL, where make exists.
- Git Bash path quirk: WSL commands must be wrapped: `wsl -d Ubuntu bash -c "…"`.
- `ELECTRON_RUN_AS_NODE=1` is injected into Claude Code tool shells on this machine and
  breaks Electron launches (the runner exits silently); unset it first:
  `Remove-Item Env:ELECTRON_RUN_AS_NODE` (PowerShell).
