// Runs inside a DedicatedWorker loaded from a file:// page — the same
// context as the app's ai-worker. Tests fetch + CacheStorage from here.
const log = (s) => self.postMessage({ log: s });

const URLS = {
  config: 'http://localhost:8912/Qwen3-Embedding-WebLLM/dist/model-repo/mlc-chat-config.json',
  wasm: 'http://localhost:8912/Qwen3-Embedding-WebLLM/dist/libs/qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu.wasm',
  shard0: 'http://localhost:8912/Qwen3-Embedding-WebLLM/dist/model-repo/params_shard_0.bin',
};

(async () => {
  log('worker origin: ' + self.location.origin);
  log('typeof caches in worker: ' + typeof caches);
  for (const [name, url] of Object.entries(URLS)) {
    try {
      const r = await fetch(url);
      log(`${name} plain fetch: status=${r.status} type=${r.type}`);
    } catch (e) {
      log(`${name} plain fetch FAILED: ${e.message}`);
    }
    try {
      const c = await caches.open('repro-worker-test');
      await c.add(url);
      log(`${name} cache.add OK`);
    } catch (e) {
      log(`${name} cache.add FAILED: ${e.message}`);
    }
  }
  try { await caches.delete('repro-worker-test'); log('cleanup done'); } catch (e) { log('cleanup failed: ' + e.message); }
  log('DONE');
})();
