#!/bin/sh
# Aplica todos os patches de pesquisa numa árvore limpa e roda a suíte. Uso: integrate.sh <worktree> <dir dos patches> <saida>
set -e
cd "$1"; git checkout -q -- . ; git clean -qfd
for p in A-adaptive D-reconcile-v2 U-recover I1-verified I2-migration; do
  if git apply "$2/$p.patch" 2>/dev/null; then echo "$p aplicado"; else echo "$p NAO aplica"; fi
done
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests --ignore=tests/test_phase4c1_openrouter_free.py \
  --ignore=tests/test_phase4c2_transport_governance.py --ignore=tests/test_phase4c1_pilot_preflight.py > "$3" 2>&1 || true
tail -1 "$3"
