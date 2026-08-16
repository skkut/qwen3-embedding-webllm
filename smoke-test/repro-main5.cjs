// Minimal Electron runner: loads a LOCAL file:// page and prints its console.
// Exits when the page logs a line containing 'DONE' (repro pages log it at
// the end) — self-closing so it can run in the foreground.
//
// Usage (from C:\Projects\AI-Images-Browser so npx resolves electron):
//   npx electron C:\Projects\Qwen3-Embedding-WebLLM\smoke-test\repro-main2.cjs
// NOTE: unset ELECTRON_RUN_AS_NODE first (injected into tool shells here).

const { app, BrowserWindow } = require('electron');
const path = require('path');

app.whenReady().then(async () => {
  const win = new BrowserWindow({
    width: 800,
    height: 600,
    show: true,
    webPreferences: { webSecurity: true, backgroundThrottling: false },
  });
  win.webContents.on('console-message', (_e, _l, message) => {
    console.log('[page]', message);
    if (message.includes('DONE')) setTimeout(() => app.exit(0), 500);
  });
  await win.loadFile(path.join(__dirname, 'repro-engine2.html'));
});
