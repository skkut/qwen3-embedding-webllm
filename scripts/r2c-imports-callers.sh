#!/bin/bash
# Print r2c.wat import section + callers of the exit/abort chain.
echo "=== imports ==="
sed -n '90,120p' /home/ksara/r2c.wat | grep import
echo "=== callers of \$fimport\$4 (proc_exit) ==="
grep -c "call \$fimport\$4" /home/ksara/r2c.wat
grep -n "call \$fimport\$4" /home/ksara/r2c.wat | grep -v "data \$0" | head -20
echo "=== callers of \$fimport\$7 ==="
grep -n "call \$fimport\$7" /home/ksara/r2c.wat | grep -v "data \$0" | head -10
echo "=== callers of \$1856 ==="
grep -c "call \$1856" /home/ksara/r2c.wat
grep -n "call \$1856" /home/ksara/r2c.wat | grep -v "data \$0" | head -10
echo "=== callers of \$1859 ==="
grep -c "call \$1859" /home/ksara/r2c.wat
grep -n "call \$1859" /home/ksara/r2c.wat | grep -v "data \$0" | head -10
echo "=== callers of \$1845 ==="
grep -c "call \$1845" /home/ksara/r2c.wat
grep -n "call \$1845" /home/ksara/r2c.wat | grep -v "data \$0" | head -10
