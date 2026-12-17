#!/bin/bash
# DUET-056: carga mista de 240 s por árvore, janelas de 30 s, uma árvore por vez.
cd /tmp
for t in m mint a2 a2int53 mi miintf54; do
  PYTHONPATH=/home/claude/$t/src python3 -P /home/claude/vx/research/veritas-externa-001/scripts/s56_soak.py $t 240 30 56 /home/claude/vx/research/veritas-externa-001/data/d56/soak_$t.json > /home/claude/vx/research/veritas-externa-001/data/d56/soak_$t.out 2> /home/claude/vx/research/veritas-externa-001/data/d56/soak_$t.err
done
touch /tmp/d56.done
