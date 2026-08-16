# Serve the workspace for the smoke test / local dev.
# Root = C:\Projects so the project folder, the app's ai-intelligence
# node_modules (web-llm ESM bundle), and the model repo are all same-origin:
#   http://localhost:8912/Qwen3-Embedding-WebLLM/smoke-test/index.html
#   http://localhost:8912/Qwen3-Embedding-WebLLM/dist/model-repo/
#   http://localhost:8912/Qwen3-Embedding-WebLLM/dist/libs/
#   http://localhost:8912/AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/index.js
#
# NOTE: port 8912 (8000 collides with ComfyUI on this machine). Keep in sync
# with the QWEN3_EMBEDDING_*_URL constants in AI-Images-Browser types.ts and
# with smoke-test/*.
#
# Stop with Ctrl+C.

param([int]$Port = 8912)
python -m http.server $Port --directory "C:\Projects" --bind 127.0.0.1
