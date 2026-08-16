#!/bin/bash
# Histogram of shim nargs-check values in r2c.wat
grep -n 'i32.ne' /home/ksara/r2c.wat | grep 'local.get \$2' | grep -oE 'i32.const [0-9]+' | sort | uniq -c | sort -rn | head -15
echo "--- lines with const 5 near nargs check ---"
grep -n 'local.get \$2)' /home/ksara/r2c.wat | grep 'i32.const 5' | head -20
