#!/bin/bash
export MLC_LLM_SOURCE_DIR=/home/user/mlc-llm-src
export TVM_SOURCE_DIR=$MLC_LLM_SOURCE_DIR/3rdparty/tvm
export TVM_HOME=$TVM_SOURCE_DIR
SCRIPT="${1:-replicate-fusetir.py}"
exec /home/user/mlc-venv/bin/python "/path/to/qwen3-embedding-webllm/patches/$SCRIPT"
