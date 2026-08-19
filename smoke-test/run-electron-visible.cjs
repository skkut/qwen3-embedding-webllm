// Same as run-electron-auto.cjs but with a VISIBLE window — mirrors the
// packaged app's actual rendering state. A hidden window imposes no display
// constraint on Chromium's adapter choice; a visible one can pin the GPU
// process to the display-connected adapter (the app's own main.mjs comment
// warns this is usually the integrated GPU on dual-GPU machines).
// Usage:  node_modules/electron/dist/electron.exe run-electron-visible.cjs <page>

const { app, BrowserWindow, session } = require('electron');

const page = process.argv[2] || 'index.html';
const URL = `http://localhost:8912/Qwen3-Embedding-WebLLM/smoke-test/${page}`;

app.whenReady().then(async () => {
  await session.defaultSession.clearCache();
  await new Promise((r) => setTimeout(r, 500));
  start();
});
const TIMEOUT_MS = 20 * 60 * 1000;

// No force_high_performance_gpu — visible-window adapter choice, 'auto'-style.
app.commandLine.appendSwitch('enable-logging');

const done = (code, logText) => {
  console.log('--- smoke log ---');
  console.log(logText);
  console.log('--- end ---');
  app.exit(code);
};

function start() {
  const win = new BrowserWindow({
    width: 1280,
    height: 900,
    show: true, // VISIBLE — display-connected adapter constraint applies
    webPreferences: { backgroundThrottling: false },
  });

  win.webContents.on('console-message', (_e, _level, message) => {
    console.log('[page]', message);
  });

  win.webContents.on('did-fail-load', (_e, code, desc) => {
    console.error('[load failed]', code, desc);
    done(1, 'did-fail-load');
  });

  win.loadURL(URL);

  const started = Date.now();
  const poll = setInterval(async () => {
    if (Date.now() - started > TIMEOUT_MS) {
      clearInterval(poll);
      console.error('[timeout] smoke test did not finish');
      let pageLog = 'TIMEOUT';
      try {
        pageLog = await win.webContents.executeJavaScript(
          'document.getElementById("log")?.textContent ?? ""',
        );
      } catch (e) { /* window gone */ }
      done(2, `TIMEOUT — page log so far:\n${pageLog}`);
      return;
    }
    try {
      const text = await win.webContents.executeJavaScript(
        'document.getElementById("log")?.textContent ?? ""',
      );
      if (text.includes('Done.')) {
        clearInterval(poll);
        const summary = /(\d+)\/(\d+) checks passed/.exec(text);
        const fail =
          /\[FAIL\]|\[unhandled (error|rejection)\]|\[ERROR\]/.test(text) ||
          (summary !== null && Number(summary[1]) < Number(summary[2]));
        done(fail ? 1 : 0, text);
      } else if (/\[FAIL\]|\[unhandled (error|rejection)\]|\[ERROR\]/.test(text)) {
        clearInterval(poll);
        done(1, text);
      }
    } catch (e) {
      // page still loading — fine
    }
  }, 2000);
}
