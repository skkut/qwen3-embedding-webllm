#!/bin/bash
# Count exact string pieces in the model wasm binary.
WASM="/home/ksara/dist/libs/qwen3-embedding-4b-q4f16_1-ctx1024_batch8-webgpu.wasm"
for s in "seq_ids size" "seq_ids" "append_lengths" "mutable container" "TypeAttr" "RelaxVM" "ICHECK" "kTVMFFIStaticObjectBegin" "rv->type_index() < ffi::TypeIndex::kTVMFFIStaticObjectBegin"; do
  n=$(grep -ao "$s" "$WASM" | wc -l)
  echo "[$n] $s"
done
