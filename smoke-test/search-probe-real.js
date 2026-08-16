// Real-corpus semantic search probe (Qwen3, app pipeline).
//
// Same replication as search-probe.js, but on the REAL corpus: 666 prompts
// parsed from the user's own library (OneDrive\Pictures\AIArt + AIGods +
// stable_diffusion) via the app's comfyUIParser. Corpus:
//   http://localhost:8912/AI-Images-Browser/scratch/prompts-corpus.json
//
// Answers, at scale:
//   - score distribution of relevant vs irrelevant hits
//   - threshold sweep 0.40..0.60 (what the app's 0.55 currently returns)
//   - prefix (model-card instructed query) vs raw query, on the app's
//     prompt-x10 doc geometry
//
// Doc text = app's buildSearchableText (normalizePrompt, prompt x10, cap
// 1600); docs embedded in batches of 4 (EMBED_BATCH_SIZE in the
// coordinator); queries embedded singly like the app.

import {
  CreateMLCEngine,
  deleteChatConfigInCache,
  deleteModelWasmInCache,
} from "../../AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/index.js";

const BASE = "http://localhost:8912/Qwen3-Embedding-WebLLM/dist";
const CORPUS_URL = "http://localhost:8912/AI-Images-Browser/scratch/prompts-corpus.json";
const MODEL_ID = "Qwen3-Embedding-4B-q4f16_1-MLC-b8";
const INSTRUCTION =
  "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ";
const BATCH = 4; // EMBED_BATCH_SIZE in semanticSearchEngine.ts
// Stride sampling: 666 -> 134 docs. Keeps GPU load low enough to coexist
// with the user's open app (a full run TDR'd the adapter at ~72s of
// sustained load — two engines on one adapter). All expected-queries'
// corpus positions are divisible by 5, so the sample keeps every target.
const STRIDE = 5;

// ── App pipeline replication (verbatim from ai-intelligence sources) ──

function normalizePrompt(prompt) {
  if (!prompt) return "";
  let normalized = prompt.toLowerCase();
  normalized = normalized.replace(/<lora:[^>]+>/gi, "");
  normalized = normalized.replace(/\b(steps?|seed|cfg\s*scale|sampler|size):\s*[\d.]+/gi, "");
  normalized = normalized.replace(/\bmodel\s+hash:\s*[a-f0-9]+/gi, "");
  normalized = normalized.replace(/\s+/g, " ").trim();
  return normalized;
}

function buildSearchableText(prompt) {
  const norm = normalizePrompt(prompt);
  if (!norm) return "";
  const repeated = Array.from({ length: 10 }, () => norm).join(" ");
  return repeated.slice(0, 1600); // SEMANTIC_TEXT_MAX_CHARS
}

function l2Normalize(vec) {
  let sum = 0;
  for (let i = 0; i < vec.length; i++) sum += vec[i] * vec[i];
  const norm = Math.sqrt(sum);
  if (norm > 0) for (let i = 0; i < vec.length; i++) vec[i] /= norm;
  return vec;
}

function cosine(a, b) {
  let dot = 0;
  const len = Math.min(a.length, b.length);
  for (let i = 0; i < len; i++) dot += a[i] * b[i];
  return dot;
}

// ── Logging ─────────────────────────────────────────────────────────

const logEl = document.getElementById("log");
const results = [];
function log(line, cls) {
  const div = document.createElement("div");
  div.className = cls ?? "";
  div.textContent = line;
  logEl.appendChild(div);
}
function check(name, pass, detail) {
  results.push(pass);
  log(`[${pass ? "PASS" : "FAIL"}] ${name}${detail ? " — " + detail : ""}`, pass ? "ok" : "fail");
}
window.addEventListener("error", (e) => {
  log(`[unhandled error] ${e.error?.stack ?? e.error ?? e.message}`, "fail");
});
window.addEventListener("unhandledrejection", (e) => {
  log(`[unhandled rejection] ${e.reason?.stack ?? e.reason}`, "fail");
});

// corpus position of the prompt each query SHOULD match (sampled above),
// null = unrelated control
const QUERIES = [
  ["a red fox in autumn leaves", 495],
  ["girl with braided hair portrait", 620],
  ["parrots perched on a branch", 220],
  ["paper quilling dragonfly art", 385],
  ["princess with long hair disney style", 165],
  ["woman in a floral dress holding a bouquet", 55],
  ["misty forest fantasy scene", 110],
  ["scarlet bird close up", 0],
  ["recipe for pasta carbonara", null],
  ["how to fix a leaking sink", null],
];

async function main() {
  const record = {
    model: `${BASE}/model-repo/`,
    model_id: MODEL_ID,
    model_lib: `${BASE}/libs/qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu.wasm`,
    model_type: 1,
    vram_required_MB: 4400,
  };

  log(`Loading web-llm bundle + wasm…  (model: ${MODEL_ID})`);
  const t0 = performance.now();
  try {
    await deleteChatConfigInCache(MODEL_ID, { model_list: [record] });
    await deleteModelWasmInCache(MODEL_ID, { model_list: [record] });
    var engine = await CreateMLCEngine(MODEL_ID, {
      appConfig: { model_list: [record] },
    });
  } catch (e) {
    check("Instantiation (wasm loads, version match)", false, `${e?.message ?? e}`);
    log(e?.stack ?? e, "fail");
    log("Done.");
    return;
  }
  log(`engine ready in ${((performance.now() - t0) / 1000).toFixed(1)}s`);

  // ── Load corpus ────────────────────────────────────────────────────
  let corpus;
  try {
    const r = await fetch(CORPUS_URL);
    corpus = await r.json();
  } catch (e) {
    log(`[ERROR] corpus fetch failed: ${e?.message ?? e}`, "fail");
    log("Done.");
    return;
  }
  log(`corpus: ${corpus.length} real prompts (sampled every ${STRIDE}rd → ${Math.ceil(corpus.length / STRIDE)} docs)`);

  // ── Index phase (batches of 4, like the app) ───────────────────────
  const sampleIdx = corpus.map((_, i) => i).filter((i) => i % STRIDE === 0);
  const texts = sampleIdx.map((i) => buildSearchableText(corpus[i].prompt));
  const docVecs = new Array(texts.length);
  const t1 = performance.now();
  let embedded = 0;
  try {
    for (let i = 0; i < texts.length; i += BATCH) {
      const chunk = texts.slice(i, i + BATCH);
      const resp = await engine.embeddings.create({ input: chunk });
      for (let j = 0; j < chunk.length; j++) {
        docVecs[i + j] = l2Normalize(new Float32Array(resp.data[j].embedding));
      }
      embedded += chunk.length;
      // Pace: the user's app is open with its own engine — a long burst of
      // back-to-back prefills TDR'd the adapter once already.
      await new Promise((r) => setTimeout(r, 40));
      if (embedded % 40 < BATCH) {
        log(`  embedded ${embedded}/${texts.length} (${((performance.now() - t1) / 1000).toFixed(0)}s)`);
      }
    }
  } catch (e) {
    check("All sampled docs embedded (no device loss)", false, `${e?.message ?? e}`);
    log(e?.stack ?? e, "fail");
    log("Done.");
    return;
  }
  log(`  embedded all ${embedded} docs in ${((performance.now() - t1) / 1000).toFixed(1)}s`);

  // ── Query phase ────────────────────────────────────────────────────
  const SWEEP = [0.40, 0.45, 0.50, 0.55, 0.60];
  const passes = { pref: 0, raw: 0, total: 0 };
  for (const [q, expectedPos] of QUERIES) {
    // rank() ids ARE corpus positions (sampleIdx[j] = every 5th index), so
    // the expected doc is the corpus position itself — no /STRIDE mapping.
    const expected = expectedPos == null ? null : corpus[expectedPos].id;
    let rp, rr;
    try {
      rp = await engine.embeddings.create({ input: [INSTRUCTION + q] });
      rr = await engine.embeddings.create({ input: [q] });
    } catch (e) {
      check(`query "${q}" embedded`, false, `${e?.message ?? e}`);
      continue;
    }
    const vPref = l2Normalize(new Float32Array(rp.data[0].embedding));
    const vRaw = l2Normalize(new Float32Array(rr.data[0].embedding));

    const rank = (v) => {
      const s = docVecs.map((d, j) => ({ id: sampleIdx[j], s: cosine(v, d) }));
      s.sort((a, b) => b.s - a.s);
      return s;
    };
    const pref = rank(vPref);
    const raw = rank(vRaw);

    const top1Pref = pref[0];
    const top1Raw = raw[0];
    const isControl = expected === null;
    const okPref = isControl ? top1Pref.s < 0.45 : top1Pref.id === expectedPos;
    const okRaw = isControl ? top1Raw.s < 0.45 : top1Raw.id === expectedPos;
    if (okPref) passes.pref++;
    if (okRaw) passes.raw++;
    passes.total++;

    const snippet = (pos) => {
      const c = corpus[pos];
      return c ? c.prompt.slice(0, 80).replace(/\s+/g, " ") : "?";
    };
    const sweep = (list) => SWEEP.map((t) => `${t}:${list.filter((x) => x.s >= t).length}`).join("  ");

    log(`\nquery "${q}"  ${isControl ? "(control)" : `→ expected corpus[${expectedPos}]`}`);
    log(`  prefixed top-3:`);
    for (const h of pref.slice(0, 3)) log(`    ${h.s.toFixed(3)}  ${snippet(h.id)}`);
    log(`  raw top-3:`);
    for (const h of raw.slice(0, 3)) log(`    ${h.s.toFixed(3)}  ${snippet(h.id)}`);
    log(`  sweep (#hits ≥ t): prefixed [${sweep(pref)}]  raw [${sweep(raw)}]`);
    log(`  top-1 correct? prefixed ${okPref ? "YES" : "no"} (${top1Pref.s.toFixed(3)})  raw ${okRaw ? "YES" : "no"} (${top1Raw.s.toFixed(3)})`,
      (okPref && okRaw) ? "ok" : "warn");
  }

  check("Relevant queries rank the expected prompt #1 (prefixed)", passes.pref >= 7, `${passes.pref}/${passes.total}`);
  check("Relevant queries rank the expected prompt #1 (raw)", passes.raw >= 7, `${passes.raw}/${passes.total}`);

  const passCount = results.filter(Boolean).length;
  log(`\n${passCount}/${results.length} checks passed.`);
  log("Done.");
}

main().catch((e) => {
  log(`[ERROR] ${e?.stack ?? e}`, "fail");
  log("Done.");
});
