#!/bin/bash
# DISTRIBUTIO 002 · P4 — medição física local (git file://, sem rede, sem GitHub): bytes enviados por push
# e recebidos por fetch ao registrar 200 mudanças de estado numa fila de 160 tarefas, em três formatos:
#   table   tabela Markdown inteira reescrita a cada mudança (como coordination/DUET_TASKS.md hoje)
#   log     log só de acréscimo (JSONL, uma linha por mudança)
#   pertask um arquivo pequeno por tarefa
# Uso: bash p4_git_transport.sh WORKDIR OUT.csv
set -euo pipefail
WD=$1; OUT=$(realpath -m "$2"); N=160; CH=200
rm -rf "$WD"; mkdir -p "$WD"
echo "mode,change,push_bytes,push_ms,fetch_bytes,fetch_ms,file_bytes" > "$OUT"
for MODE in table log pertask; do
  B="$WD/$MODE.git"; A="$WD/$MODE-w"; R="$WD/$MODE-r"
  git init -q --bare "$B"; git clone -q "$B" "$A" 2>/dev/null
  cd "$A"; git config user.email x@x; git config user.name x
  python3 -I - "$MODE" "$N" <<'PY'
import sys, os
mode, n = sys.argv[1], int(sys.argv[2])
if mode == "table":
    open("queue.md","w").write("| ID | Dest | Estado | Missão | Relatório |\n|---|---|---|---|---|\n" + "".join(f"| T-{i:03d} | claude-duet | READY | Missão de pesquisa número {i} com descrição de tamanho típico | Pendente |\n" for i in range(n)))
elif mode == "log":
    open("events.jsonl","w").write("".join(f'{{"seq":{i},"task":"T-{i:03d}","state":"READY","mission":"Missão de pesquisa número {i} com descrição de tamanho típico"}}\n' for i in range(n)))
else:
    os.makedirs("tasks", exist_ok=True)
    for i in range(n):
        open(f"tasks/T-{i:03d}.md","w").write(f"state: READY\nmission: Missão de pesquisa número {i} com descrição de tamanho típico\nreport: Pendente\n")
PY
  git add -A; git commit -qm init; git push -q origin HEAD:refs/heads/q 2>/dev/null
  git clone -q -b q "$B" "$R" 2>/dev/null
  for c in $(seq 1 $CH); do
    i=$(( (c * 37) % N )); st=$([ $((c % 2)) = 1 ] && echo RUNNING || echo DONE)
    python3 -I - "$MODE" "$i" "$st" "$c" <<'PY'
import sys
mode, i, st, c = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
tid = f"T-{i:03d}"
if mode == "table":
    L = open("queue.md").read().split("\n")
    L = [ (f"| {tid} | claude-duet | {st} | Missão de pesquisa número {i} com descrição de tamanho típico | commit abc{c:04d} |") if l.startswith(f"| {tid} |") else l for l in L]
    open("queue.md","w").write("\n".join(L))
elif mode == "log":
    open("events.jsonl","a").write(f'{{"seq":{160+c},"task":"{tid}","state":"{st}","report":"commit abc{c:04d}"}}\n')
else:
    p = f"tasks/{tid}.md"; L = open(p).read().split("\n")
    L[0] = f"state: {st}"; L[2] = f"report: commit abc{c:04d}"
    open(p,"w").write("\n".join(L))
PY
    git commit -qam "c$c"
    t0=$(date +%s%N); pb=$(git push --progress origin HEAD:refs/heads/q 2>&1 | grep -o 'Writing objects: 100%[^|]*' | grep -oE '[0-9.]+ (bytes|KiB)' | tail -1); t1=$(date +%s%N)
    t2=$(date +%s%N); fb=$(cd "$R" && git fetch --progress origin q 2>&1 | grep -o 'Receiving objects: 100%[^|]*' | grep -oE '[0-9.]+ (bytes|KiB)' | tail -1; cd "$R" && git merge -q --ff-only FETCH_HEAD); t3=$(date +%s%N)
    conv() { v=${1%% *}; u=${1##* }; [ "$u" = KiB ] && python3 -I -c "print(int(float('$v')*1024))" || echo "${v:-0}"; }
    fsz=$( [ $MODE = pertask ] && du -cb tasks | tail -1 | cut -f1 || du -b $( [ $MODE = table ] && echo queue.md || echo events.jsonl ) | cut -f1 )
    echo "$MODE,$c,$(conv "${pb:-0 bytes}"),$(( (t1-t0)/1000000 )),$(conv "${fb:-0 bytes}"),$(( (t3-t2)/1000000 )),$fsz" >> "$OUT"
  done
  cd - >/dev/null
done
