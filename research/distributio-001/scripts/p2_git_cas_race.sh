#!/usr/bin/env bash
# DISTRIBUTIO 001 · P2 — corrida física de escrita condicionada via git push.
# Dois clones do ramo de pesquisa reivindicam a mesma linha de um arquivo de fila
# de teste (research/distributio-001/race/queue.md) e fazem push ao mesmo tempo.
# Push sem --force só é aceito se o ref remoto ainda for o lido (CAS por ref).
# Só escreve no ramo research/cloud/distributio-001. Uso: p2_git_cas_race.sh WORKDIR ROUNDS OUT.csv
set -u
W="$1"; ROUNDS="$2"; OUT="$3"
BR=research/cloud/distributio-001
URL=https://github.com/MaxxArtes/ai-coordinator
F=research/distributio-001/race/queue.md
mkdir -p "$W"; cd /
for a in A B; do
  [ -d "$W/$a/.git" ] || git clone -q --depth 5 --branch "$BR" "$URL" "$W/$a"
  git -C "$W/$a" config user.name "Claude Duet race $a"; git -C "$W/$a" config user.email noreply@anthropic.com
done
echo "round,agent,push_ok,push_ms,retry_ok,retry_ms" > "$OUT"
for r in $(seq 1 "$ROUNDS"); do
  for a in A B; do
    git -C "$W/$a" fetch -q --depth 5 origin "$BR" && git -C "$W/$a" reset -q --hard "origin/$BR"
    mkdir -p "$W/$a/$(dirname $F)"
    printf '| R%s | claimed-by-%s | %s |\n' "$r" "$a" "$(date -u +%FT%T.%NZ)" >> "$W/$a/$F"
    git -C "$W/$a" add "$F"; git -C "$W/$a" commit -qm "P2 race round $r claim by $a"
  done
  for a in A B; do
    ( s=$(date +%s%N); if git -C "$W/$a" push -q origin "$BR" 2>/dev/null; then ok=1; else ok=0; fi
      e=$(date +%s%N); echo "$ok $(( (e-s)/1000000 ))" > "$W/res_$a" ) &
  done
  wait
  for a in A B; do
    read ok ms < "$W/res_$a"; rok=NA; rms=NA
    if [ "$ok" = 0 ]; then
      # perdedor relê, vê que a linha já foi reivindicada e NÃO reescreve a reivindicação
      s=$(date +%s%N)
      git -C "$W/$a" fetch -q --depth 5 origin "$BR"
      if git -C "$W/$a" show "origin/$BR:$F" | grep -q "| R$r |"; then rok=yielded; else rok=missing; fi
      git -C "$W/$a" reset -q --hard "origin/$BR"
      e=$(date +%s%N); rms=$(( (e-s)/1000000 ))
    fi
    echo "$r,$a,$ok,$ms,$rok,$rms" >> "$OUT"
  done
  sleep 2
done
cat "$OUT"
