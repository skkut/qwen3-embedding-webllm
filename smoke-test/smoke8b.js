// Qwen3-Embedding-8B → web-llm 0.2.84 smoke test (isolation variant).
//
// Same 6 checks as smoke.js (the 4B's 6/6 gate) against the 8B build, with
// ONE app-side addition: the gpuPreference requestDevice shim inlined before
// engine creation (tvmjs hardcodes a 1 GiB maxBufferSize; the 8B's f16
// embedding table is 1,157 MiB — the app patch raises the request to the
// adapter's own cap). Purpose: decide whether the packaged app's
// DXGI_ERROR_DEVICE_HUNG during 8B embedding is intrinsic to the build
// (reproduces here) or an app interplay (passes here).
//
// Served from C:\Projects on :8912 (scripts/serve.ps1) — same-origin with
// the app's ai-intelligence/node_modules web-llm bundle.

import {
  CreateMLCEngine,
  deleteChatConfigInCache,
  deleteModelWasmInCache,
} from "../../AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/index.js";

const BASE = "http://localhost:8912/Qwen3-Embedding-WebLLM/dist";
const MODEL_ID = "Qwen3-Embedding-8B-q4f16_1-MLC";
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

async function main() {
  if (navigator.gpu) {
    try {
      const adapter = await navigator.gpu.requestAdapter();
      installRequestDevicePatch(adapter); // BEFORE CreateMLCEngine
      let desc = "null";
      if (adapter) {
        try {
          const info = await adapter.requestAdapterInfo?.();
          desc = info
            ? `${info.vendor} / ${info.architecture} / ${info.device}`
            : `${adapter.name ?? adapter.vendor ?? "unknown"}`;
        } catch {
          desc = `${adapter.name ?? adapter.vendor ?? "unknown"}`;
        }
        desc += ` (fallback=${adapter.isFallbackAdapter})`;
      }
      log(`GPU adapter: ${desc}`);
    } catch (e) {
      log(`GPU adapter: requestAdapter() threw ${errDetail(e)}`);
    }
  } else {
    log("GPU: navigator.gpu undefined");
  }

  log(`Loading web-llm bundle + wasm…  (model: ${MODEL_ID})`);
  log(`  model url : ${BASE}/qwen3-embedding-8b-q4f16_1-MLC/`);
  log(`  model lib : ${BASE}/libs/qwen3-embedding-8b-q4f16_1-ctx2048_batch2-webgpu.wasm`);

  const record = {
    model: `${BASE}/qwen3-embedding-8b-q4f16_1-MLC/`,
    model_id: MODEL_ID,
    model_lib: `${BASE}/libs/qwen3-embedding-8b-q4f16_1-ctx2048_batch2-webgpu.wasm`,
    // Numeric enum value (ModelType.embedding === 1) — pipeline dispatch
    // in lib/index.js uses strict equality against the enum.
    model_type: 1,
    vram_required_MB: 6900,
  };

  const t0 = performance.now();
  let engine;
  try {
    await deleteChatConfigInCache(MODEL_ID, { model_list: [record] });
    await deleteModelWasmInCache(MODEL_ID, { model_list: [record] });
    engine = await CreateMLCEngine(MODEL_ID, {
      appConfig: { model_list: [record] },
    });
  } catch (e) {
    check("Instantiation (wasm loads, version match)", false, `${e?.message ?? e}`);
    log(e?.stack ?? e);
    return;
  }
  check("Instantiation (wasm loads, version match)", true, `${((performance.now() - t0) / 1000).toFixed(1)}s`);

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
    });
  } catch (e) {
    check("Batch embed completes", false, `${e?.message ?? e}`);
    log(e?.stack ?? e);
    return;
  }
  const secs = ((performance.now() - t1) / 1000).toFixed(1);
  log(`  done in ${secs}s — prompt_tokens=${resp.usage.prompt_tokens}, prefill_tokens/s=${resp.usage.extra.prefill_tokens_per_s.toFixed(1)}`);
  const [a, b, c, q, qi] = resp.data.map((d) => d.embedding);

  const names = ["a(docA)", "b(docB)", "c(docC)", "q(query)", "qi(instr)"];
  const rows = [a, b, c, q, qi];
  log("embeddings head (first 8 values each):");
  for (const [i, r] of rows.entries()) {
    log(`  ${names[i]}: ${r.slice(0, 8).map((v) => v.toFixed(4)).join(" ")}`);
  }
  log("cosine matrix:");
  for (const [i, r] of rows.entries()) {
    const line = rows.map((s, j) => (j < i ? "      " : cosine(r, s).toFixed(4))).join(" ");
    log(`  ${names[i]}: ${line}`);
  }
  check("Dimension == 4096", a.length === 4096, `got ${a.length}`);
  check("Output rows L2-normalized", [a, b, c, q, qi].every((v) => Math.abs(norm(v) - 1) < 1e-3),
    [a, b, c, q, qi].map(norm).map((n) => n.toFixed(4)).join(", "));

  const sim = cosine(a, c);   // related pair
  const unrel = cosine(a, b); // unrelated pair
  check("Similar pair closer than unrelated", sim > unrel,
    `cos(a,c)=${sim.toFixed(4)} vs cos(a,b)=${unrel.toFixed(4)}`);

  const qRaw = cosine(q, a);  // raw query vs docA
  const qIns = cosine(qi, a); // instructed query vs docA
  check("Instruction prefix improves query→doc (asymmetric)", qIns > qRaw,
    `instructed=${qIns.toFixed(4)} vs raw=${qRaw.toFixed(4)}`);

  // Single-text probes (batch=1) — the batch-size-2 build must accept them.
  log("\nSingle-text probes (batch=1, no padding)…");
  const probes = [
    ["a-solo(docA)", docA],
    ["c-solo(docC)", docC],
    ["q-solo(query)", query],
    ["qi-solo(instr)", INSTRUCTION + query],
  ];
  for (const [name, text] of probes) {
    const r = await engine.embeddings.create({ input: text });
    const v = r.data[0].embedding;
    log(`  ${name}: ${v.slice(0, 8).map((x) => x.toFixed(4)).join(" ")}` +
      `  cos(batch-a)=${cosine(v, a).toFixed(4)} cos(batch-qi)=${cosine(v, qi).toFixed(4)}`);
  }

  // Long-input regression (the ctx-2048 rebuild driver): 1600-char Japanese
  // metadata tokenizes ~1300 tokens — the 1024 build rejected it.
  log("\nLong-input probe (1600 chars of Japanese — the app's per-image metadata)…");
  const ja = "猫が窓辺の日なたで眠っている。庭には満開の桜、ピンクの花びらが風に舞っている。";
  const longText = ja.repeat(70).slice(0, 1600);
  let longResp;
  try {
    longResp = await engine.embeddings.create({ input: longText });
    const v = longResp.data[0].embedding;
    log(`  ${longText.length} chars → prompt_tokens=${longResp.usage.prompt_tokens} (L2=${norm(v).toFixed(4)})`);
    check("Long input (>1024 tokens) accepted",
      longResp.usage.prompt_tokens > 1024 && Math.abs(norm(v) - 1) < 1e-3,
      `${longResp.usage.prompt_tokens} tokens, normalized, head=${v.slice(0, 4).map((x) => x.toFixed(4)).join(" ")}`);
  } catch (e) {
    check("Long input (>1024 tokens) accepted", false, `${e?.message ?? e}`);
  }

  const passCount = results.filter(Boolean).length;
  log(`\n${passCount}/${results.length} checks passed.`);
  log("Done. Close the tab; model wasm/weights remain cached for re-runs.");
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

main().catch((e) => {
  log(`[ERROR] ${errDetail(e)}`);
});
