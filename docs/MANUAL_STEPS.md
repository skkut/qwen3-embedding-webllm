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

## 3. GPU / VRAM tuning (if the 4B build is too heavy)

Profile is **q4f16_1, ctx 1024, batch 8 → ~4.8 GB VRAM**. On a smaller GPU:

- Rebuild with `--context-window-size 512 --prefill-chunk-size 512 --max-batch-size 4`
  in `gen-config.sh` + a matching compile script rename (and a new `QWEN3_EMBEDDING_LIB_URL`
  + record). VRAM ≈ 3 GB.
- Or the smaller **Qwen3-Embedding-0.6B** through the identical pipeline (same patches
  apply — same architecture family; re-run convert/gen-config/compile with the 0.6B
  model dir).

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
