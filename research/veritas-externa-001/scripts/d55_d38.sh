#!/bin/bash
# DUET-055 parte 2: despachante adaptativo em processos reais, sementes novas (roda sozinho, depois do lote 1).
while [ ! -f /tmp/d55.done ]; do sleep 5; done
cd /tmp
for s in 4 5 6; do
  D38_TREE=/home/claude/ma python3 -P /home/claude/vx/research/veritas-externa-001/scripts/d38_physical_dispatch.py fis $s /home/claude/vx/research/veritas-externa-001/data/d55/d38_fis_ma_s$s.json 2>/home/claude/vx/research/veritas-externa-001/data/d55/d38_fis_ma_s$s.err
  D38_TREE=/home/claude/ma181 python3 -P /home/claude/vx/research/veritas-externa-001/scripts/d38_physical_dispatch.py fis $s /home/claude/vx/research/veritas-externa-001/data/d55/d38_fis_ma181_s$s.json 2>/home/claude/vx/research/veritas-externa-001/data/d55/d38_fis_ma181_s$s.err
done
touch /tmp/d55b.done
