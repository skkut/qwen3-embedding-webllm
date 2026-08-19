// Qwen3-Embedding-8B → web-llm 0.2.84 combo smoke (app engine shape).
//
// smoke8b.js proved the 8B passes 6/6 ALONE. The packaged app's
// DXGI_ERROR_DEVICE_HUNG must then come from an app-interplay. This page
// mirrors the app's engine EXACTLY (shared-engine.ts):
//   - ONE CreateMLCEngine([chatId, embedId]) call — Hermes-3-Llama-3.2-3B
//     (prebuilt record + sliding_window_size:-1 override) + the 8B custom
//     record, both resident
//   - the app's worst-case embed: a BATCH of two 1600-char CJK metadata
//     texts (b=2 × ~1950 tokens — the 2 GiB attention path, never tested
//     in isolation)
//   - a chat completion through the same engine (auto-tagging routing)
//
// If this passes on the forced dGPU, the remaining app delta is GPU
// SELECTION: the app runs 'auto' preference (no force_high_performance_gpu)
// and Chromium ignores powerPreference on Windows — so the packaged app may
// have run the 8B on the iGPU, where it doesn't fit (TDR → DEVICE_HUNG).

import {
  CreateMLCEngine,
  deleteChatConfigInCache,
  deleteModelWasmInCache,
  prebuiltAppConfig,
} from "../../AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/index.js";

const EMBED_BASE = "http://localhost:8912/Qwen3-Embedding-WebLLM/dist";
const EMBED_ID = "Qwen3-Embedding-8B-q4f16_1-MLC";
const CHAT_ID = "Hermes-3-Llama-3.2-3B-q4f16_1-MLC";
const INSTRUCTION =
  "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ";

const logEl = document.getElementById("log");
function log(line, ok) {
  const div = document.createElement("div");
  div.className = ok === true ? "ok" : ok === false ? "fail" : "";
  div.textContent = line;
  logEl.appendChild(div);
}

window.addEventListener("error", (e) => {
  log(`[unhandled error] ${e.error?.stack ?? e.error ?? e.message}`);
});
window.addEventListener("unhandledrejection", (e) => {
  log(`[unhandled rejection] ${e.reason?.stack ?? e.reason}`);
});

// ── App-shim mirror (gpuPreference.ts installRequestDevicePatch) ──────
let requestDevicePatched = false;
function installRequestDevicePatch(adapter) {
  if (requestDevicePatched) return;
  const proto = Object.getPrototypeOf(adapter);
  if (!proto || typeof proto.requestDevice !== "function") return;
  const originalRequestDevice = proto.requestDevice;
  proto.requestDevice = function (descriptor) {
    const requiredLimits = { ...(descriptor?.requiredLimits ?? {}) };
    const limits = this.limits;
    if (limits) {
      if (typeof limits.maxBufferSize === "number") {
        requiredLimits.maxBufferSize = Math.max(
          requiredLimits.maxBufferSize ?? 0,
          limits.maxBufferSize,
        );
      }
      if (typeof limits.maxStorageBufferBindingSize === "number") {
        requiredLimits.maxStorageBufferBindingSize = Math.max(
          requiredLimits.maxStorageBufferBindingSize ?? 0,
          limits.maxStorageBufferBindingSize,
        );
      }
    }
    return originalRequestDevice.call(this, { ...descriptor, requiredLimits });
  };
  requestDevicePatched = true;
  log("[shim] GPUAdapter.prototype.requestDevice patched (raise to adapter caps)");
}

const results = [];
function check(name, pass, detail) {
  results.push(pass);
  log(`[${pass ? "PASS" : "FAIL"}] ${name}${detail ? " — " + detail : ""}`, pass);
}

function dot(a, b) {
  let s = 0;
  for (let i = 0; i < a.length; i++) s += a[i] * b[i];
  return s;
}
function norm(v) {
  return Math.sqrt(dot(v, v));
}
function cosine(a, b) {
  return dot(a, b) / (norm(a) * norm(b));
}

function errDetail(e) {
  if (e == null) return "undefined";
  if (typeof e === "string") return e;
  if (e?.stack) return e.stack;
  if (e?.message) return typeof e.message === "string" ? e.message : JSON.stringify(e.message);
  try {
    const flat = {};
    for (const k of Object.getOwnPropertyNames(e)) {
      const v = e[k];
      flat[k] = typeof v === "object" && v !== null ? (v?.message ?? String(v)) : v;
    }
    return JSON.stringify(flat);
  } catch {
    return String(e);
  }
}

async function describeAdapter() {
  try {
    const adapter = await navigator.gpu.requestAdapter();
    installRequestDevicePatch(adapter);
    if (!adapter) return "adapter: null";
    // adapter.info is a promise (requestAdapterInfo is deprecated/absent).
    const info = adapter.info && typeof adapter.info.then === "function"
      ? await adapter.info
      : adapter.info;
    const name = info
      ? `${info.vendor ?? ""} / ${info.architecture ?? ""} / ${info.device ?? ""}`
      : `${adapter.name ?? adapter.vendor ?? "unknown"}`;
    const maxBuf = adapter.limits?.maxBufferSize ?? "?";
    return `adapter: ${name} (fallback=${adapter.isFallbackAdapter}) maxBufferSize=${maxBuf} (${(maxBuf / 1024 / 1024 / 1024).toFixed(1)} GiB)`;
  } catch (e) {
    return `adapter: requestAdapter() threw ${errDetail(e)}`;
  }
}

async function main() {
  log(await describeAdapter());

  const chatRecord = prebuiltAppConfig.model_list.find((m) => m.model_id === CHAT_ID);
  if (!chatRecord) {
    check("Prebuilt chat record found", false, `${CHAT_ID} missing from prebuiltAppConfig`);
    return;
  }
  // shared-engine.ts patch: only one of context_window_size /
  // sliding_window_size can be positive — Hermes prebuilt carries a huge
  // context_window_size, so the app pins sliding_window_size to -1.
  const chatRecordPatched = {
    ...chatRecord,
    overrides: { ...(chatRecord.overrides || {}), sliding_window_size: -1 },
  };
  const embedRecord = {
    model: `${EMBED_BASE}/qwen3-embedding-8b-q4f16_1-MLC/`,
    model_id: EMBED_ID,
    model_lib: `${EMBED_BASE}/libs/qwen3-embedding-8b-q4f16_1-ctx2048_batch2-webgpu.wasm`,
    model_type: 1, // ModelType.embedding
    vram_required_MB: 6900,
  };
  const modelList = [chatRecordPatched, embedRecord];

  log(`Loading engine: CreateMLCEngine([${CHAT_ID}, ${EMBED_ID}]) — both records resident…`);

  const t0 = performance.now();
  let engine;
  try {
    // evictStaleLocalModelCache mirror: localhost embed URL → clear config/wasm.
    await deleteChatConfigInCache(EMBED_ID, { model_list: modelList });
    await deleteModelWasmInCache(EMBED_ID, { model_list: modelList });
    engine = await CreateMLCEngine([CHAT_ID, EMBED_ID], {
      appConfig: { model_list: modelList },
    });
  } catch (e) {
    check("Instantiation (two-record engine)", false, `${e?.message ?? e}`);
    log(e?.stack ?? e);
    return;
  }
  check("Instantiation (two-record engine)", true, `${((performance.now() - t0) / 1000).toFixed(1)}s`);

  const docA = "A cat sleeping on a warm windowsill in the afternoon sun.";
  const docB = "The stock market rallied after the central bank cut interest rates.";
  const docC = "An orange tabby cat curled up next to a sunlit window.";
  const query = "cats sleeping near sunny windows";

  log("\nEmbedding 5 texts (2 documents, 1 related doc, query, instructed query)…");
  const t1 = performance.now();
  let resp;
  try {
    resp = await engine.embeddings.create({
      input: [docA, docB, docC, query, INSTRUCTION + query],
      model: EMBED_ID, // app always routes explicitly (two records resident)
    });
  } catch (e) {
    check("Batch embed completes", false, `${e?.message ?? e}`);
    log(e?.stack ?? e);
    return;
  }
  const secs = ((performance.now() - t1) / 1000).toFixed(1);
  log(`  done in ${secs}s — prompt_tokens=${resp.usage.prompt_tokens}, prefill_tokens/s=${resp.usage.extra.prefill_tokens_per_s.toFixed(1)}`);
  const [a, b, c, q, qi] = resp.data.map((d) => d.embedding);

  check("Dimension == 4096", a.length === 4096, `got ${a.length}`);
  check("Output rows L2-normalized", [a, b, c, q, qi].every((v) => Math.abs(norm(v) - 1) < 1e-3),
    [a, b, c, q, qi].map(norm).map((n) => n.toFixed(4)).join(", "));

  const sim = cosine(a, c);
  const unrel = cosine(a, b);
  check("Similar pair closer than unrelated", sim > unrel,
    `cos(a,c)=${sim.toFixed(4)} vs cos(a,b)=${unrel.toFixed(4)}`);

  const qRaw = cosine(q, a);
  const qIns = cosine(qi, a);
  check("Instruction prefix improves query→doc (asymmetric)", qIns > qRaw,
    `instructed=${qIns.toFixed(4)} vs raw=${qRaw.toFixed(4)}`);

  // ── The app's worst case: batch-2 × ~1950-token CJK metadata ─────────
  // SemanticSearchEngine truncates metadata to ≤1600 chars; two long
  // entries in one batch = b=2 × s≈1950 → the full-size attention buffers
  // (f32 [2, 32, 2048, 2048] = 2 GiB at maxBufferSize). NEVER tested alone.
  log("\nApp worst case: batch of 2 × 1600-char CJK metadata (b=2, s≈1950 each)…");
  const ja1 = "猫が窓辺の日なたで眠っている。庭には満開の桜、ピンクの花びらが風に舞っている。";
  const ja2 = "夕暮れの海岸線、水平線に沈む太陽が海面をオレンジに染めている。波の音が聞こえる。";
  const longA = ja1.repeat(70).slice(0, 1600);
  const longB = ja2.repeat(70).slice(0, 1600);
  let longResp;
  try {
    const t2 = performance.now();
    longResp = await engine.embeddings.create({
      input: [longA, longB],
      model: EMBED_ID,
    });
    const secs2 = ((performance.now() - t2) / 1000).toFixed(1);
    const toks = longResp.usage.prompt_tokens;
    log(`  ${secs2}s — prompt_tokens=${toks} (${longA.length}+${longB.length} chars)`);
    const ok = longResp.data.length === 2 &&
      toks > 2048 &&
      longResp.data.every((d) => Math.abs(norm(d.embedding) - 1) < 1e-3);
    check("Batch-2 × long CJK (2 GiB attention path)", ok,
      ok ? `${toks} tokens total, both rows normalized` : `data=${longResp.data.length} toks=${toks}`);
  } catch (e) {
    check("Batch-2 × long CJK (2 GiB attention path)", false, `${e?.message ?? e}`);
    log(e?.stack ?? e);
  }

  // ── Chat completion through the same engine (auto-tagging routing) ───
  log("\nChat completion through the same engine (model: chatId)…");
  try {
    const chatResp = await engine.chat.completions.create({
      messages: [{ role: "user", content: "Reply with exactly: OK" }],
      max_tokens: 8,
      model: CHAT_ID,
    });
    const text = chatResp.choices?.[0]?.message?.content?.trim() ?? "";
    log(`  chat → "${text}"`);
    check("Chat completion routes with both models resident", text.length > 0, `"${text}"`);
  } catch (e) {
    check("Chat completion routes with both models resident", false, `${e?.message ?? e}`);
    log(e?.stack ?? e);
  }

  // ── Sustained indexing pattern (the app's Δ loop) ────────────────────
  // Coordinator EMBED_BATCH_SIZE=4, back-to-back over the whole library.
  // The single worst-case batch above tests the PATH; this tests the HEAT:
  // minutes of continuous b2×long prefill with buffers recycled per call.
  // A TDR (DXGI_ERROR_DEVICE_HUNG) under sustained load would land here.
  log("\nSustained indexing (20 rounds × batch-4 long CJK — the app's Δ loop)…");
  const rounds = 20;
  let sustainedOk = true;
  for (let r = 0; r < rounds; r++) {
    const t = performance.now();
    try {
      const resp = await engine.embeddings.create({
        input: [longA, longB, longA, longB], // 4 texts → web-llm chunks 2×2
        model: EMBED_ID,
      });
      const secs = ((performance.now() - t) / 1000).toFixed(1);
      const ok = resp.data.length === 4 &&
        resp.data.every((d) => Math.abs(norm(d.embedding) - 1) < 1e-3);
      if (!ok) sustainedOk = false;
      if (r % 5 === 4 || !ok) {
        log(`  round ${r + 1}/${rounds}: ${secs}s, tokens=${resp.usage.prompt_tokens}${ok ? "" : " — NON-NORMALIZED!"}`);
      }
      if (!ok) break;
    } catch (e) {
      sustainedOk = false;
      log(`[FAIL] sustained round ${r + 1}: ${e?.message}`);
      log(e?.stack ?? e);
      break;
    }
  }
  check("Sustained indexing survives (20 × batch-4 long)", sustainedOk,
    sustainedOk ? "20/20 rounds, all rows normalized" : "round failed");

  // ── Device-alive sanity: embeddings still correct after the sustained run
  let alive = false;
  try {
    const r = await engine.embeddings.create({
      input: [docA, docB, docC, query, INSTRUCTION + query],
      model: EMBED_ID,
    });
    const [a2, b2, c2] = r.data.map((d) => d.embedding);
    const sim2 = cosine(a2, c2);
    const unrel2 = cosine(a2, b2);
    alive = a2.length === 4096 && sim2 > unrel2 && Math.abs(norm(a2) - 1) < 1e-3;
    log(`  post-run sanity: cos(a,c)=${sim2.toFixed(4)} vs cos(a,b)=${unrel2.toFixed(4)}`);
  } catch (e) {
    log(`[FAIL] post-run sanity embed: ${e?.message}`);
  }
  check("Device alive after sustained run (sanity embed)", alive, alive ? "ordering + norm preserved" : "failed");

  const passCount = results.filter(Boolean).length;
  log(`\n${passCount}/${results.length} checks passed.`);
  log("Done. Close the tab; model wasm/weights remain cached for re-runs.");
}

main().catch((e) => {
  log(`[ERROR] ${errDetail(e)}`);
});
