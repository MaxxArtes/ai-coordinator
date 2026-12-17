#!/bin/bash
# DUET-055: reprodução com sementes novas nas árvores integradas e nas bases.
D=/home/claude/vx/research/veritas-externa-001; O=/home/claude/vx/research/veritas-externa-001/data/d55; cd /tmp
for s in 7 8 9; do
  PYTHONPATH=/home/claude/m/src python3 -P $D/scripts/b1_cancel_race_physical.py main 100 $s > $O/b1_main_$s.jsonl 2>$O/b1_main_$s.err
  PYTHONPATH=/home/claude/mint/src python3 -P $D/scripts/b1_cancel_race_physical.py mint 100 $s --cli-fix-v11 > $O/b1_mint_$s.jsonl 2>$O/b1_mint_$s.err
  PYTHONPATH=/home/claude/a2/src python3 -P $D/scripts/b1_cancel_race_physical.py alpha2 100 $s > $O/b1_alpha2_$s.jsonl 2>$O/b1_alpha2_$s.err
  PYTHONPATH=/home/claude/a2int53/src python3 -P $D/scripts/b1_cancel_race_physical.py a2int53 100 $s --cli-fix-v11 > $O/b1_a2int53_$s.jsonl 2>$O/b1_a2int53_$s.err
done
for t in m mint a2 a2int53 mi miintf54; do
  SEEDS=4,5,6 PYTHONPATH=/home/claude/$t/src python3 -P $D/scripts/t29_hidden_tasks.py $t $O/t29_$t.json 2>$O/t29_$t.err
  SEEDS=4,5,6 PYTHONPATH=/home/claude/$t/src python3 -P $D/scripts/t33_bootstrap_ambiguity.py $t $O/t33_$t.json 2>$O/t33_$t.err
done
for s in 4 5 6; do
  PYTHONPATH=/home/claude/mi/src python3 -P $D/scripts/d40_pd17_integrated.py --seed $s --n 120 --variant baseline > $O/d40_ref_mi_s$s.json 2>$O/d40_ref_mi_s$s.err
  PYTHONPATH=/home/claude/miintf54/src python3 -P $D/scripts/d40_pd17_integrated.py --seed $s --n 120 --variant baseline > $O/d40_unch_miintf54_s$s.json 2>$O/d40_unch_miintf54_s$s.err
  PYTHONPATH=/home/claude/miintf54/src python3 -P $D/scripts/d40_pd17_integrated.py --seed $s --n 120 --variant fixed > $O/d40_fixed_miintf54_s$s.json 2>$O/d40_fixed_miintf54_s$s.err
done
for s in 6 7 8; do
  PYTHONPATH=/home/claude/m/src python3 -P $D/scripts/s35b_kill_during_writes.py $s $O/s35b_main_s$s.json > /dev/null 2>$O/s35b_main_s$s.err
  PYTHONPATH=/home/claude/mint/src python3 -P $D/scripts/s35b_kill_during_writes.py $s $O/s35b_mint_s$s.json > /dev/null 2>$O/s35b_mint_s$s.err
done
touch /tmp/d55.done
