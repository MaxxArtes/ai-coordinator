#!/bin/bash
# DUET-055 parte 3: comparação diferencial da busca por texto, main x main integrada, sementes novas.
while [ ! -f /tmp/d55b.done ]; do sleep 5; done
cd /tmp; mkdir -p /home/claude/vx/research/veritas-externa-001/data/d55/diff
for t in m mint; do
  for s in 21 22; do PYTHONPATH=/home/claude/$t/src python3 -P /home/claude/vx/research/veritas-externa-001/scripts/d45_differential.py /home/claude/vx/research/veritas-externa-001/data/d55/diff/${t}_s$s.json $s 3000 300 2>>/home/claude/vx/research/veritas-externa-001/data/d55/diff/err_$t.txt; done
  PYTHONPATH=/home/claude/$t/src python3 -P /home/claude/vx/research/veritas-externa-001/scripts/d45_differential.py /home/claude/vx/research/veritas-externa-001/data/d55/diff/${t}_s23_safe.json 23 3000 300 2000 mostlysafe 2>>/home/claude/vx/research/veritas-externa-001/data/d55/diff/err_$t.txt
  PYTHONPATH=/home/claude/$t/src python3 -P /home/claude/vx/research/veritas-externa-001/scripts/d45_differential.py /home/claude/vx/research/veritas-externa-001/data/d55/diff/${t}_s24_cap50.json 24 3000 300 50 2>>/home/claude/vx/research/veritas-externa-001/data/d55/diff/err_$t.txt
done
touch /tmp/d55c.done
