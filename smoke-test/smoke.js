// Qwen3-Embedding-4B → web-llm 0.2.84 smoke test.
//
// Served from C:\Projects (scripts/serve.ps1: python -m http.server 8912
// --directory C:\Projects) so the page, the model repo, and the app's
// node_modules are same-origin:
//   /Qwen3-Embedding-WebLLM/smoke-test/index.html
//   /Qwen3-Embedding-WebLLM/dist/libs/*.wasm   (compiled model lib)
//   /AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/index.js
//
// Model weights come from HF (the local dist/model-repo was removed after
// the 2026-08-16 HF migration — this gate mirrors the app's production
// record in ai-intelligence/src/core/types.ts):
//   https://huggingface.co/skkut/qwen3-embedding-4b-q4f16_1-MLC-b2/resolve/main/
//
// Checks (in order):
//   1. Instantiation + wasm loads (the version-match gate — mxbai failed here)
//   2. Embedding dimension == 2560
//   3. Output rows are L2-normalized (norm ≈ 1)
//   4. Cosine(similar pair) > Cosine(unrelated pair)
//   5. Asymmetric: query WITH the Qwen3 instruction matches docs better than
//      the raw query does (Instruct: … Query: … prefix).
//   6. Long input (>1024 tokens — the app's 1600-char CJK metadata) accepted:
//      regression gate for the ctx-2048 rebuild (the 1024 build threw
//      EmbeddingExceedContextWindowSizeError at 1296 tokens).

import {
  CreateMLCEngine,
  deleteChatConfigInCache,
  deleteModelWasmInCache,
} from "../../AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/index.js";

const BASE = "http://localhost:8912/Qwen3-Embedding-WebLLM/dist";
const MODEL_ID = "Qwen3-Embedding-4B-q4f16_1-MLC-b8";
// Public HF repo — web-llm appends resolve/main/ (cleanModelUrl) to the
// record's model URL, which already ends in resolve/main/ (no junction
// needed, unlike the localhost 8B repo in smoke8b*.js).
const MODEL_URL = "https://huggingface.co/skkut/qwen3-embedding-4b-q4f16_1-MLC-b2/resolve/main/";
const LIB_URL = `${MODEL_URL}qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu.wasm`;
const INSTRUCTION =
  "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ";

const logEl = document.getElementById("log");
function log(line, ok) {
  const div = document.createElement("div");
  div.className = ok === true ? "ok" : ok === false ? "fail" : "";
  div.textContent = line;
  logEl.appendChild(div);
}

// Unhandled wasm/runtime errors surface as window events, not rejections —
// capture them WITH stacks so init failures are diagnosable from the log.
window.addEventListener("error", (e) => {
  log(`[unhandled error] ${e.error?.stack ?? e.error ?? e.message}`);
});
window.addEventListener("unhandledrejection", (e) => {
  log(`[unhandled rejection] ${e.reason?.stack ?? e.reason}`);
});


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
  // Which adapter WebGPU actually got (Chromium ignores powerPreference on
  // Windows — the default adapter may be the iGPU after a display change).
  if (navigator.gpu) {
    try {
      const adapter = await navigator.gpu.requestAdapter();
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
  log(`  model url : ${MODEL_URL}`);
  log(`  model lib : ${LIB_URL}`);

  const record = {
    model: MODEL_URL,
    model_id: MODEL_ID,
    model_lib: LIB_URL,
    // Numeric enum value (ModelType.embedding === 1) — the pipeline
    // dispatch in lib/index.js uses strict equality against the enum;
    // the string "embedding" would silently select the LLM pipeline.
    model_type: 1,
    vram_required_MB: 4400,
  };

  const t0 = performance.now();
  let engine;
  try {
    // web-llm caches model files in CacheStorage keyed by URL. The local
    // repo's config/wasm change across rebuilds while the URLs stay the
    // same, so the cache serves STALE entries — e.g. a 1024-ctx config next
    // to a 2048-ctx wasm → EmbeddingChunkingUnsupportedError (the 2026-08-15
    // failure: disk config already 2048, cache still held 1024). HF repo
    // URLs are immutable per build, so staleness is gone — the deletes stay
    // as a gate-honesty measure (config/wasm re-fetched each run, ~6.5 MB).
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
    throw e;
  }
  const secs = ((performance.now() - t1) / 1000).toFixed(1);
  log(`  done in ${secs}s — prompt_tokens=${resp.usage.prompt_tokens}, prefill_tokens/s=${resp.usage.extra.prefill_tokens_per_s.toFixed(1)}`);
  const [a, b, c, q, qi] = resp.data.map((d) => d.embedding);

  // Degenerate-output diagnostics: print the first 8 values of each row and
  // the full pairwise cosine matrix, so identical-vector / repeated-row /
  // wrong-pooling failures are distinguishable at a glance.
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
  check("Dimension == 2560", a.length === 2560, `got ${a.length}`);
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

  // Single-text probes (batch=1, no padding): discriminates input-side
  // collapse (batch rows 0-3 == docA's true embedding) from wrong pooling
  // position (batch rows 0-3 != any single-text embedding).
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

  // Long-input regression (the reason for the ctx-2048 rebuild): the app
  // caps built text at 1600 chars (SEMANTIC_TEXT_MAX_CHARS); Japanese
  // metadata tokenizes ~0.86 tok/char → ~1300 tokens, which the 1024 build
  // rejected (EmbeddingExceedContextWindowSizeError, size 1296). A 1600-char
  // Japanese document must now be accepted — and the guard is exercised only
  // if the input actually exceeds 1024 tokens, hence the self-check below.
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
  // web-llm/MLC errors are often plain dicts ({code, message, data}) — stringify them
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
