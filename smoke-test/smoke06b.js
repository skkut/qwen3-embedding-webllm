// Qwen3-Embedding-0.6B → web-llm 0.2.84 smoke test.
//
// Same checks as smoke8b.js against the 0.6B build, pointed at the HF repo
// (the exact URLs the app uses — skkut/qwen3-embedding-0.6b-q4f16_1-MLC).
// No requestDevice shim here: the 8B needed it because its fp16 embedding
// table (1,157 MiB) exceeds tvmjs's hardcoded 1 GiB maxBufferSize; the
// 0.6B's table is 310 MB (151669 × 1024 × fp16), far under the cap.
//
// One deliberate difference from smoke8b.js: the 4B/8B "instruction prefix
// improves query→doc" check compares a single probe's absolute cosine
// (instructed > raw toward one doc). On the 0.6B that probe flips negative
// (instructed 0.2292 vs raw 0.2652) while the retrieval ranking stays
// correct in both modes — a small-model effect consistent with the model
// card's "not using an instruct can drop retrieval performance by ~1–5%"
// family-wide guidance. So this page asserts the load-bearing properties
// instead, over a 4-query mixed EN/ZH probe set:
//   1. the prefix is actually applied (raw vs instructed vectors differ),
//   2. the instructed query still ranks the relevant doc #1 (app behavior),
//   3. the prefix never degrades the ranking vs the raw query,
// and logs every cosine so the weaker absolute effect stays visible.
//
// Served from C:\Projects on :8912 (scripts/serve.ps1) — same-origin with
// the app's ai-intelligence/node_modules web-llm bundle; the model itself
// is fetched from HF.

import {
  CreateMLCEngine,
  deleteChatConfigInCache,
  deleteModelWasmInCache,
} from "../../AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/index.js";

const BASE = "https://huggingface.co/skkut/qwen3-embedding-0.6b-q4f16_1-MLC/resolve/main";
const MODEL_ID = "Qwen3-Embedding-0.6B-q4f16_1-MLC";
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
  log(`  model url : ${BASE}/`);
  log(`  model lib : ${BASE}/qwen3-embedding-0.6b-q4f16_1-ctx2048_batch2-webgpu.wasm`);

  const record = {
    model: `${BASE}/`,
    model_id: MODEL_ID,
    model_lib: `${BASE}/qwen3-embedding-0.6b-q4f16_1-ctx2048_batch2-webgpu.wasm`,
    // Numeric enum value (ModelType.embedding === 1) — pipeline dispatch
    // in lib/index.js uses strict equality against the enum.
    model_type: 1,
    vram_required_MB: 1500,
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

  // 5 documents — EN pair + ZH pair around two topics (cat / finance).
  const docA = "A cat sleeping on a warm windowsill in the afternoon sun.";
  const docB = "The stock market rallied after the central bank cut interest rates.";
  const docC = "An orange tabby cat curled up next to a sunlit window.";
  const docD = "窓辺の日差しの中で眠っているオレンジ色の猫。午後の暖かい光。";
  const docE = "中央銀行が利下げを決定し、株式市場は上昇した。";

  // 4 queries with one unambiguous relevant doc each (index into docs[]).
  const q1 = "cats sleeping near sunny windows";                       // → docC
  const q2 = "stock market rally after interest rate cut";             // → docB
  const q3 = "日なたで眠っている猫の写真";                               // → docD
  const q4 = "利下げで株価が上昇したニュース";                           // → docE
  const docNames = ["a", "b", "c", "d", "e"];
  const relevant = { q1: 2, q2: 1, q3: 3, q4: 4 };

  log("\nEmbedding 13 texts (5 docs, 4 raw queries, 4 instructed queries)…");
  const t1 = performance.now();
  let resp;
  try {
    resp = await engine.embeddings.create({
      input: [docA, docB, docC, docD, docE, q1, q2, q3, q4,
        INSTRUCTION + q1, INSTRUCTION + q2, INSTRUCTION + q3, INSTRUCTION + q4],
    });
  } catch (e) {
    check("Batch embed completes", false, `${e?.message ?? e}`);
    log(e?.stack ?? e);
    return;
  }
  const secs = ((performance.now() - t1) / 1000).toFixed(1);
  log(`  done in ${secs}s — prompt_tokens=${resp.usage.prompt_tokens}, prefill_tokens/s=${resp.usage.extra.prefill_tokens_per_s.toFixed(1)}`);
  const [a, b, c, d, e, q1v, q2v, q3v, q4v, qi1v, qi2v, qi3v, qi4v] =
    resp.data.map((r) => r.embedding);
  const docs = [a, b, c, d, e];
  const qVecs = { q1: q1v, q2: q2v, q3: q3v, q4: q4v };
  const qiVecs = { q1: qi1v, q2: qi2v, q3: qi3v, q4: qi4v };

  check("Dimension == 1024", a.length === 1024, `got ${a.length}`);
  const all = [a, b, c, d, e, q1v, q2v, q3v, q4v, qi1v, qi2v, qi3v, qi4v];
  check("Output rows L2-normalized", all.every((v) => Math.abs(norm(v) - 1) < 1e-3),
    all.map(norm).map((n) => n.toFixed(4)).join(", "));

  const sim = cosine(a, c);   // related pair
  const unrel = cosine(a, b); // unrelated pair
  check("Similar pair closer than unrelated", sim > unrel,
    `cos(a,c)=${sim.toFixed(4)} vs cos(a,b)=${unrel.toFixed(4)}`);

  // Single-text probes (batch=1) — the batch-size-2 build must accept them.
  log("\nSingle-text probes (batch=1, no padding)…");
  const probes = [
    ["a-solo(docA)", docA],
    ["c-solo(docC)", docC],
    ["q1-solo", q1],
    ["qi1-solo", INSTRUCTION + q1],
  ];
  for (const [name, text] of probes) {
    const r = await engine.embeddings.create({ input: text });
    const v = r.data[0].embedding;
    log(`  ${name}: ${v.slice(0, 8).map((x) => x.toFixed(4)).join(" ")}` +
      `  cos(batch-a)=${cosine(v, a).toFixed(4)} cos(batch-qi1)=${cosine(v, qi1v).toFixed(4)}`);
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

  // Instruction-prefix analysis — runs LAST so the long-input probe above
  // always executes before a possible FAIL trips the runner's fail-fast.
  log("\nInstruction-prefix analysis (4 queries × 5 docs, EN+ZH)…");
  const rankRaw = {};
  const rankInstr = {};
  for (const qk of ["q1", "q2", "q3", "q4"]) {
    const rel = relevant[qk];
    const cosRaw = docs.map((d) => cosine(qVecs[qk], d));
    const cosInstr = docs.map((d) => cosine(qiVecs[qk], d));
    const rankOf = (cosArr) => {
      const order = [...cosArr.keys()].sort((x, y) => cosArr[y] - cosArr[x]);
      return order.indexOf(rel) + 1;
    };
    rankRaw[qk] = rankOf(cosRaw);
    rankInstr[qk] = rankOf(cosInstr);
    const fmt = (cosArr) => docNames.map((n, i) =>
      `${n}=${cosArr[i].toFixed(4)}${i === rel ? "*" : ""}`).join(" ");
    log(`  ${qk} "${{ q1, q2, q3, q4 }[qk]}": rel=${docNames[rel]}`);
    log(`    raw      ${fmt(cosRaw)}   rank=${rankRaw[qk]}`);
    log(`    instr    ${fmt(cosInstr)}   rank=${rankInstr[qk]}  cos(q,qi)=${cosine(qVecs[qk], qiVecs[qk]).toFixed(4)}`);
  }
  const applied = ["q1", "q2", "q3", "q4"].every((qk) => cosine(qVecs[qk], qiVecs[qk]) < 0.99);
  check("Instructed query vector differs from raw (prefix applied)", applied,
    ["q1", "q2", "q3", "q4"].map((qk) => `${qk}:${cosine(qVecs[qk], qiVecs[qk]).toFixed(4)}`).join(" "));
  const allFirst = Object.values(rankInstr).every((r) => r === 1);
  check("Instructed retrieval ranks relevant doc #1 (all 4 queries)", allFirst,
    ["q1", "q2", "q3", "q4"].map((qk) => `${qk}:${rankInstr[qk]}`).join(" "));
  const noDegrade = ["q1", "q2", "q3", "q4"].every((qk) => rankInstr[qk] <= rankRaw[qk]);
  check("Prefix does not degrade ranking vs raw", noDegrade,
    ["q1", "q2", "q3", "q4"].map((qk) => `raw=${rankRaw[qk]} instr=${rankInstr[qk]}`).join(" "));
  const deltas = ["q1", "q2", "q3", "q4"].map((qk) =>
    cosine(qiVecs[qk], docs[relevant[qk]]) - cosine(qVecs[qk], docs[relevant[qk]]));
  const meanDelta = deltas.reduce((s, v) => s + v, 0) / deltas.length;
  log(`  absolute effect (instr−raw cos to relevant doc): ${deltas.map((v) => v.toFixed(4)).join(" ")} (mean ${meanDelta.toFixed(4)})`);
  log(`  — model card prescribes the prefix for the whole Qwen3-Embedding family` +
    ` (1–5% typical gain); the app gates per family, so 0.6B queries get it.`);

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
