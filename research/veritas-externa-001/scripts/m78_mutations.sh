#!/bin/bash
# Mutações para o teste corrigido de P-E63 (P-T78): cada uma deve fazer o teste falhar no 3.12 e no 3.13.
T=/home/claude/mint_full75; W=$(mktemp -d); cp -a $T/src $T/tests $W/
for mut in "import urllib.request" "import http.client" "import email.message" "import tomllib" "import urllib.error"; do
  rm -rf $W/src; cp -a $T/src $W/src
  sed -i "0,/^import threading/s//import threading\n$mut/" $W/src/ai_coordinator/storage.py
  grep -q "^$mut" $W/src/ai_coordinator/storage.py || { echo "MUTACAO NAO APLICADA: $mut"; continue; }
  for v in 3.12 3.13; do
    (cd $W && PATH=/usr/bin:/bin PYTHONPATH=/tmp/py311shim:$W/src python$v -m pytest -q -p no:cacheprovider tests/test_e63_lazy_stdlib.py -k context >/dev/null 2>&1)
    [ $? -ne 0 ] && r=pega || r=ESCAPA; echo "$mut py$v: $r"
  done
done
rm -rf $W
