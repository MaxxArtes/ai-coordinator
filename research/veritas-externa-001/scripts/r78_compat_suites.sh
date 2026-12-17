#!/bin/bash
# Usage: r78_compat_suites.sh PYVER OUTDIR TREE...   (pytest puro do 3.13 por caminho; nada instalado)
v=$1; out=$2; shift 2
for t in "$@"; do
  cd /home/claude/$t || continue
  PATH=/usr/bin:/bin PYTHONPATH=/tmp/py311shim:/home/claude/$t/src timeout 900 python$v -m pytest -q -p no:cacheprovider \
    --continue-on-collection-errors --junitxml=$out/${t}_py$v.xml /home/claude/$t/tests > $out/${t}_py$v.out 2>&1
  echo "$t py$v rc=$? $(tail -1 $out/${t}_py$v.out)" >> $out/execucao.txt
done
