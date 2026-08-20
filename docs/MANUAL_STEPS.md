# Manual steps (for the user)

Everything that needs *your* hand, token, or machine, in the order it matters.

## 1. Right now: how to try it (no publishing needed)

```powershell
# terminal A — serve the workspace (model repo + libs + smoke page)
C:\Projects\Qwen3-Embedding-WebLLM\scripts\serve.ps1

# terminal B — headless smoke test (first run: ~2.7 GB download + shader compile,
# up to ~20 min). Use the packaged-app Chromium, not a random browser.
cd C:\Projects\AI-Images-Browser
Remove-Item Env:ELECTRON_RUN_AS_NODE      # machine quirk — otherwise Electron exits silently
npx electron C:\Projects\Qwen3-Embedding-WebLLM\smoke-test\run-electron.cjs
```

It exits 0 with a log of 5/5 checks. Or open
`http://localhost:8912/Qwen3-Embedding-WebLLM/smoke-test/index.html` in a WebGPU browser.

**In the app**: Settings → AI Intelligence → embedding model → "Qwen3 Embedding 4B
(2560d)". The server must be running (localhost:8912) while the model is selected;
switching models triggers a full re-index.

## 2. Publish the model to HuggingFace (when the packaged app needs it)

The wasm + weights are currently served from your machine (`localhost:8912`, dies on
reboot); a packaged app must fetch them from HF instead. **Everything to upload is
staged and verified in one folder:**

```
C:\Projects\Qwen3-Embedding-WebLLM\dist\hf-upload\qwen3-embedding-4b-q4f16_1-MLC-b2\
```

(New builds — e.g. `qwen3-embedding-8b-q4f16_1-MLC` — stage the same way: copy the
converted `dist/<model>-<quant>-MLC/` folder plus the compiled wasm into
`dist/hf-upload/<model>-<quant>-MLC/`, keeping both cache manifests — BUILD_STEPS §7.)

(82 files, ~2.1 GB: batch-2 config, both cache manifests, 74 shards, tokenizer files,
the wasm — md5 305769DE = the deployed ctx2048/batch2 build. Do NOT upload from
`dist\model-repo\` — its `resolve\main` junction makes the upload tool recurse into a
copy of itself.)

```powershell
# one-time. NOTE: huggingface_hub 1.0+ renamed the CLI — it's "hf" now (hf.exe),
# not "huggingface-cli" (removed). Verified against installed 1.27.0 help.
hf auth login                            # opens your browser; or paste a token from
                                         # huggingface.co/settings/tokens
hf auth whoami                           # → your username, confirms login

# optional — hf upload auto-creates the repo if it doesn't exist; this just makes
# it explicit. (Alias: hf repo create ...; --type model is the default.)
hf repos create <you>/qwen3-embedding-4b-q4f16_1-MLC-b2 --type model

# upload the CONTENTS of the staging folder to the repo ROOT.
# The SECOND "." is PATH_IN_REPO and is required: without it the files would land
# in a NESTED folder named after the local dir, and web-llm's resolve/main/
# requests would 404. (--repo-type model is the default; omitted.)
cd C:\Projects\Qwen3-Embedding-WebLLM\dist\hf-upload\qwen3-embedding-4b-q4f16_1-MLC-b2
hf upload <you>/qwen3-embedding-4b-q4f16_1-MLC-b2 . .
```

~2.1 GB — expect ~5–15 min. Large files are auto-LFS'd. **Verify after upload:**

```powershell
(Invoke-WebRequest -UseBasicParsing "https://huggingface.co/<you>/qwen3-embedding-4b-q4f16_1-MLC-b2/resolve/main/mlc-chat-config.json").StatusCode   # → 200
(Invoke-WebRequest -UseBasicParsing "https://huggingface.co/<you>/qwen3-embedding-4b-q4f16_1-MLC-b2/resolve/main/qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu.wasm").StatusCode  # → 200
```

### Status: DONE (2026-08-16)

Published to **`skkut/qwen3-embedding-4b-q4f16_1-MLC-b2`** (public). `ai-intelligence`
is already swapped to the HF URLs (types.ts constants) and rebuilt; `friendlyError`
now points at HF instead of serve.ps1. Verified end-to-end:

- 11 key files → 200 (anonymous HEAD; public is required — web-llm 0.2.84 has no
  token plumbing for private repos).
- Engine repro against the HF URLs (`smoke-test/repro-engine2.html`, now pointed at
  HF) logs **ENGINE OK** — Hermes + Qwen3, all 74 shards (2158 MB) fetched through
  HF with zero cache failures.
- App gate green: `npm run build:ai` + `npx tsc -b` + `npx vitest run` (449/449).

The localhost server (serve.ps1, port 8912) is **no longer needed by the app** — it
survives only in this project's own smoke tests.

## 3. GPU / VRAM tuning / other model sizes

Shipped profile is **q4f16_1, ctx 2048, batch 2 → ~4.4 GB VRAM**. The build scripts are
parameterized (`scripts/common-env.sh`) — one pipeline for the whole Qwen3-Embedding
family, per-model folders under `hf-model/<size>/` and
`dist/qwen3-embedding-<size>-<quant>-MLC/`:

- **Qwen3-Embedding-8B at q4f16_1**: `MODEL_SIZE=8b QUANT=q4f16_1` — ~6 GB
  weights (embeddings stay fp16), ~7.5–8 GB VRAM total (fits the 15.6 GiB card).
  **Why not 8-bit?** This toolchain's 8-bit path is fp8, and fp8 cannot build
  for WebGPU: TVM's wasm codegen only emits f16/f32 (WebGPU has no fp8 type),
  and the fp8 block-scale quantizer requires a pre-quantized fp8 checkpoint
  (Qwen publishes none; the community FP8-DYNAMIC repos are per-channel W8A8,
  which the loader rejects). q4f16_1 is the effective VRAM-friendly build for
  this target — 16.5 GB fp16 → ~6 GB. **Status: DONE (2026-08-17)** — published
  to `skkut/qwen3-embedding-8b-q4f16_1-MLC` (commit 1e1efd82, verified 200 on
  config/wasm/shards). Build quirk fixed upstream of this repo: the 8B
  checkpoint declares `tie_word_embeddings=false` but ships no `lm_head.weight`;
  the qwen3 patches tie the head for embedding models (unused for embeddings).
- Smaller ctx: `CTX_WINDOW=512 MAX_BATCH=4` → VRAM ≈ 3 GB (4B).
- **Qwen3-Embedding-0.6B**: `MODEL_SIZE=0.6b` — same patches apply (same architecture
  family); fewer attention heads mean the batch-2 dispatch cap is more lenient.
  **Status: DONE (2026-08-19)** — published to
  `skkut/qwen3-embedding-0.6b-q4f16_1-MLC` (commit 7392b05, verified 200 on
  config/wasm/shards). 9 shards, ~341 MB download, dim 1024, ~1.5 GB VRAM;
  embeddings genuinely tied (no `lm_head` — the tie patch was a no-op).
  Integrated into the app as "Qwen3 Embedding 0.6B (1024d)" and smoke-tested in
  packaged Chromium against the HF URLs: 8/8 checks, incl. the 1436-token
  long-input regression (the ctx-2048 rebuild driver). The instruction prefix's
  absolute cosine gain is smaller than on the 4B/8B (family guidance: 1–5%), so
  the smoke's prefix check asserts ranking correctness across a 4-query EN/ZH
  probe set rather than a single cosine — the app gates the prefix per family.

Runtime GPU on this machine: **vulkan:0 = NVIDIA RTX 5070 Ti (15.6 GiB)** — the app
already forces the high-performance adapter.

## 4. Deploy the app (your step, as always)

Run `build-prod.ps1` in the app repo **when you choose** — never run it unprompted.
The Qwen3 feature ships as soon as it's built, but remember the localhost server must
be reachable until the HF publish (step 2) is done.

## 5. Toolchain gotchas if you ever rebuild

- The emscripten patch (wasm-opt pseudo-feature filter) lives in your WSL emsdk
  install — **re-apply if emsdk is reinstalled** (TOOLCHAIN.md, landmine 4).
- Keep the venv pinned (dev246/dev5 wheels + tvm-ffi@21e30c3). Unpinned `pip install`
  silently upgrades to a mismatched generation (TOOLCHAIN.md, landmine 1).
- `ELECTRON_RUN_AS_NODE=1` is injected into Claude Code tool shells on this machine —
  unset it before any Electron launch from those shells.
