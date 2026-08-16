# Qwen3-Embedding-4B → MLC → web-llm

Compile [Qwen/Qwen3-Embedding-4B](https://huggingface.co/Qwen/Qwen3-Embedding-4B) to an
MLC format the [SilkStack AI-Images-Browser](https://github.com/…) app can load in
**@mlc-ai/web-llm 0.2.84** (its embedding provider), because web-llm ships **no prebuilt
record** for Qwen3-Embedding (only arctic-embed m/s).

**Status (2026-08-16): DONE — compiled, published on HuggingFace, and now the app's
default embedding model.** The model repo is public at
**[skkut/qwen3-embedding-4b-q4f16_1-MLC-b2](https://huggingface.co/skkut/qwen3-embedding-4b-q4f16_1-MLC-b2)**
(ctx 2048 · max_batch 2 · wasm md5 `305769de`). The SilkStack app fetches it straight from
HF — no local server needed. See [docs/APP_INTEGRATION.md](docs/APP_INTEGRATION.md) for the
app side and [docs/STATUS-2026-08-16.md](docs/STATUS-2026-08-16.md) for the acceptance record.

## What's here

```
Qwen3-Embedding-WebLLM/                 (committed layout; heavy dirs are gitignored)
├── docs/               BUILD_STEPS · APP_INTEGRATION · MANUAL_STEPS · TOOLCHAIN · STATUS-*
├── patches/            mlc-llm source patches (apply to the pinned clone) + web-llm guide
├── scripts/            the whole pipeline: convert → gen-config → compile → copy → serve
├── smoke-test/         standalone web-llm harness + headless Electron runner (sources)
├── ref/                reference artifacts from the arctic-embed MLC repo
└── min_repro.py        minimal repro script
```

Gitignored — local-only, regenerate per `docs/BUILD_STEPS.md`: `dist/` (weights + wasm,
published on HF), `hf-model/` (8.4 GB download), `mlc-llm/` (pinned clone), `emsdk/`,
`spirv-tools/`, `.venv/`, smoke-test logs/bundles.

Artifact versions: mlc-llm **2f78caa4** → tvm **837cb9de1** → tvm-ffi **b2c7712d**
(re-pinned 2026-08-16, supersedes the original `21e30c3` — verify before every compile
with `scripts/precheck-repin.sh`); mlc-ai-nightly-cpu **0.26.dev246** +
mlc-llm-nightly-cpu **0.26.dev5** (the Linux wheels of that generation — the whole
toolchain runs in **WSL2 Ubuntu**); emsdk **3.1.56**; web-llm **0.2.84** (host, in the
app's `ai-intelligence/node_modules`).

## Quick start (dev)

```powershell
# 1. Serve the workspace (model repo + web-llm bundle + smoke page), same origin:
scripts\serve.ps1            # http://localhost:8912, root = C:\Projects

# 2. Headless smoke test (first run downloads weights + compiles shaders, up to ~20 min):
cd C:\Projects\AI-Images-Browser
$env:ELECTRON_RUN_AS_NODE = $null   # machine quirk — unset or Electron exits silently
npx electron C:\Projects\Qwen3-Embedding-WebLLM\smoke-test\run-electron.cjs
```

Or open `http://localhost:8912/Qwen3-Embedding-WebLLM/smoke-test/index.html` in a
browser with WebGPU (the Electron runner is the authoritative gate — it uses the same
Chromium the packaged app ships with).

## Reproducing the build

Every step is scripted and documented:

| Step | Script / doc |
|---|---|
| Weight conversion (q4f16_1) | `scripts/convert-weight.sh` (WSL) |
| Config generation (ctx1024/b8) | `scripts/gen-config.sh` (WSL) |
| wasm compile (webgpu) | `scripts/compile-webgpu.sh` (WSL, 20–60 min) |
| Copy WSL artifacts to Windows | `scripts/copy-dist.ps1` |
| Model repo assembly (tensor-cache manifest) | `docs/BUILD_STEPS.md` §5 |
| Full rebuild from scratch | `docs/BUILD_STEPS.md` |
| Toolchain landmines (tvm-ffi ABI, call_tir DPS, TVM_HOME, wasm-opt) | `docs/TOOLCHAIN.md` |

## Caveats to internalize (all fixed, all documented)

1. **tvm-ffi ABI**: the dev246 wheels were built against tvm-ffi pin `21e30c3`; the PyPI
   release is a descendant with a different `object.h` → instant AV. Build at the pin.
2. **call_tir DPS convention**: outputs come *after* inputs — the stock
   `llama_rope_with_position_map` violates this; a patched helper fixes it.
3. **TVM_HOME ≠ TVM_SOURCE_DIR**: `mlc_llm compile --device webgpu` locates the wasm
   runtime via `TVM_HOME`; export both.
4. **wasm-opt rejects LLVM pseudo-features**: LLVM stamps `+bulk-memory-opt` /
   `+call-indirect-overlong` into the wasm feature section; emscripten 3.1.56 needs a
   one-line patch to filter them.
5. **web-llm `ModelType` is a numeric enum**: custom records must use `model_type: 1`,
   not `"embedding"` — the string silently selects the LLM pipeline.
6. **`model` URLs must end in `/resolve/main/`**: web-llm rewrites the URL to that
   suffix and joins every filename onto it — local repos must nest files under
   `resolve/main/` (HF layout), or the first fetch 404s and init fails with a
   misleading `Cache: Request failed` error.

Details in [docs/TOOLCHAIN.md](docs/TOOLCHAIN.md).
