#!/bin/bash
export MLC_LLM_SOURCE_DIR=/home/ksara/mlc-llm-src
export TVM_SOURCE_DIR=$MLC_LLM_SOURCE_DIR/3rdparty/tvm
export TVM_HOME=$TVM_SOURCE_DIR
SCRIPT="${1:-replicate-fusetir.py}"
exec /home/ksara/mlc-venv/bin/python "/mnt/c/Projects/Qwen3-Embedding-WebLLM/patches/$SCRIPT"
