#!/bin/bash
# DUET-057: ataques de DUET-037/042/043/046/048 repetidos nas bases e nas árvores integradas (material privado).
S=/home/claude/vx/research/veritas-externa-001/scripts; cd /tmp
for t in m mint a2 a2int53 miintf54; do
  T=/home/claude/$t
  for x in s42_path_containment s42c_landlock_worker s43_mailbox_write s43b_mailbox_broker_swap s46_approvals s48_credentials s48_corrupt s48_diskfull; do
    timeout 600 python3 -P $S/$x.py $T /home/claude/vx/research/veritas-externa-001/data/d57/${x}_$t.json > /home/claude/vx/research/veritas-externa-001/data/d57/${x}_$t.out 2> /home/claude/vx/research/veritas-externa-001/data/d57/${x}_$t.err
  done
  [ $t = a2 -o $t = a2int53 ] && timeout 600 python3 -P $S/s42b_broker_e2e.py $T /home/claude/vx/research/veritas-externa-001/data/d57/s42b_broker_e2e_$t.json > /home/claude/vx/research/veritas-externa-001/data/d57/s42b_$t.out 2> /home/claude/vx/research/veritas-externa-001/data/d57/s42b_$t.err
  timeout 300 python3 -P $S/s42d_read_memory.py $T 256 > /home/claude/vx/research/veritas-externa-001/data/d57/s42d_$t.out 2> /home/claude/vx/research/veritas-externa-001/data/d57/s42d_$t.err
  PYTHONPATH=$T/src timeout 300 python3 -P $S/d37b_stored_secrets.py /home/claude/vx/research/veritas-externa-001/data/d57/d37b_$t.json > /home/claude/vx/research/veritas-externa-001/data/d57/d37b_$t.out 2> /home/claude/vx/research/veritas-externa-001/data/d57/d37b_$t.err
done
touch /tmp/d57.done
