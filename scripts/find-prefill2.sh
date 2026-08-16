#!/bin/bash
echo "=== baseline: lines mentioning prefill ==="
grep -n 'prefill' /home/ksara/baseline.wat | head -20
echo "=== r2c: lines mentioning prefill ==="
grep -n 'prefill' /home/ksara/r2c.wat | head -20
