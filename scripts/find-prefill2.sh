#!/bin/bash
echo "=== baseline: lines mentioning prefill ==="
grep -n 'prefill' /home/user/baseline.wat | head -20
echo "=== r2c: lines mentioning prefill ==="
grep -n 'prefill' /home/user/r2c.wat | head -20
