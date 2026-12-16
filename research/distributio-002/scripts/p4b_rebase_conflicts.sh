#!/bin/bash
# DISTRIBUTIO 002 · P4b — medição física local: dois escritores mudam tarefas DIFERENTES ao mesmo tempo;
# o segundo push é recusado (CAS do git) e ele tenta `git pull --rebase`. Conta conflitos textuais por formato.
#   logunion = log com `merge=union` no .gitattributes (ablação)
# Uso: bash p4b_rebase_conflicts.sh WORKDIR OUT.csv ROUNDS SEED
set -euo pipefail
WD=$1; OUT=$(realpath -m "$2"); ROUNDS=$3; SEED=$4; N=160
rm -rf "$WD"; mkdir -p "$WD"
echo "mode,round,task_a,task_b,second_push_rejected,rebase_conflict" > "$OUT"
edit() { python3 -I - "$1" "$2" "$3" <<'PY'
import sys, os
mode, i, tag = sys.argv[1], int(sys.argv[2]), sys.argv[3]
tid = f"T-{i:03d}"
if mode == "table":
    L = open("queue.md").read().split("\n")
    L = [f"| {tid} | claude-duet | RUNNING | Missão {i} | {tag} |" if l.startswith(f"| {tid} |") else l for l in L]
    open("queue.md","w").write("\n".join(L))
elif mode in ("log", "logunion"):
    open("events.jsonl","a").write(f'{{"task":"{tid}","state":"RUNNING","by":"{tag}"}}\n')
else:
    open(f"tasks/{tid}.md","w").write(f"state: RUNNING\nmission: Missão {i}\nreport: {tag}\n")
PY
}
for MODE in table log logunion pertask; do
  B="$WD/$MODE.git"; git init -q --bare "$B"
  S="$WD/$MODE-seed"; git clone -q "$B" "$S" 2>/dev/null; cd "$S"; git config user.email x@x; git config user.name x
  python3 -I - "$MODE" "$N" <<'PY'
import sys, os
mode, n = sys.argv[1], int(sys.argv[2])
if mode == "table":
    open("queue.md","w").write("| ID | Dest | Estado | Missão | Relatório |\n|---|---|---|---|---|\n" + "".join(f"| T-{i:03d} | claude-duet | READY | Missão {i} | Pendente |\n" for i in range(n)))
elif mode in ("log", "logunion"):
    if mode == "logunion": open(".gitattributes","w").write("events.jsonl merge=union\n")
    open("events.jsonl","w").write("".join(f'{{"task":"T-{i:03d}","state":"READY"}}\n' for i in range(n)))
else:
    os.makedirs("tasks"); [open(f"tasks/T-{i:03d}.md","w").write(f"state: READY\nmission: Missão {i}\nreport: Pendente\n") for i in range(n)]
PY
  git add -A; git commit -qm init; git push -q origin HEAD:refs/heads/main 2>/dev/null; cd - >/dev/null
  for W in a b; do git clone -q -b main "$B" "$WD/$MODE-$W" 2>/dev/null; git -C "$WD/$MODE-$W" config user.email $W@x; git -C "$WD/$MODE-$W" config user.name $W; done
  for r in $(seq 1 $ROUNDS); do
    read ta tb < <(python3 -I -c "import random; r=random.Random($SEED*1000+$r); a,b=r.sample(range($N),2); print(a,b)")
    for W in a b; do (cd "$WD/$MODE-$W" && git pull -q --rebase origin main >/dev/null 2>&1 || true); done
    (cd "$WD/$MODE-a" && edit $MODE $ta a$r && git commit -qam "a$r" && git push -q origin main 2>/dev/null)
    cd "$WD/$MODE-b"; edit $MODE $tb b$r; git commit -qam "b$r"
    rej=0; conf=0
    git push -q origin main 2>/dev/null || rej=1
    if [ $rej = 1 ]; then
      if git pull -q --rebase origin main >/dev/null 2>&1; then git push -q origin main 2>/dev/null || true
      else conf=1; git rebase --abort; git reset -q --hard origin/main; fi
    fi
    cd - >/dev/null
    echo "$MODE,$r,$ta,$tb,$rej,$conf" >> "$OUT"
  done
done
