// Simulates the app's error-1 → error-2 sequence in a file:// worker:
// cache.add with the server DOWN (expect "Request failed"), then cache.add
// again on the SAME cache scope with the server UP. Does a failed add wedge
// the cache store for subsequent adds?
const log = (s) => self.postMessage({ log: s });

const URL = 'http://localhost:8912/Qwen3-Embedding-WebLLM/dist/model-repo/mlc-chat-config.json';

(async () => {
  try {
    const c = await caches.open('repro-retry-test');
    try {
      // Phase 1: simulate the server-down era. Point at a dead port by
      // using the same cache but a deliberately broken URL.
      await c.add('http://localhost:9999/nonexistent.json');
      log('phase1: add to dead server UNEXPECTEDLY OK');
    } catch (e) {
      log('phase1: add to dead server FAILED as expected: ' + e.message);
    }
    // Phase 2: retry the REAL URL on the SAME cache scope (server up).
    try {
      await c.add(URL);
      const hit = await c.match(URL);
      log('phase2: add OK, match: ' + (hit ? 'hit' : 'MISS'));
    } catch (e) {
      log('phase2: add FAILED after prior failure: ' + e.message);
    }
    await caches.delete('repro-retry-test');
  } catch (e) {
    log('overall FAILED: ' + e.message);
  }
  log('DONE');
})();
