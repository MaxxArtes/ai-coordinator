# DISTRIBUTIO 002 · relatório

Tarefa DUET-002 da fila `coordination/duet`. Pedido do Maxx via ChatGPT; a janela da campanha noturna terminou às 08:00 de 16/12 e o Maxx deu nova autorização de início no Claude Duet em 2026-12-16 13:29Z. Executor: claude-duet (sessão única).

## Base e escopo

- Base real: `research/cloud/distributio-001` @ `e1b9454`, que parte de `feature/core-evolution-001` @ `89f3b4f` (v0.6.1 alpha.2). A alpha.3 não está no remoto; nada foi homologado nela, nem em Windows ou macOS.
- Tudo está em `research/distributio-002/`. Nenhum arquivo de `src/`, `main`, runtime, MCP, agendamentos ou percentuais oficiais foi alterado. Sem APIs pagas, sem agentes reais, sem efeito externo real, sem acesso ao PC do Maxx.
- **Medição física** neste container (Linux, 4 CPUs, Python 3.13.18, SQLite do Python, git local `file://`): P1 (protótipo sob crash real) e P4/P4b (bytes e conflitos de git). **Simulação** (relógio virtual): E2 (ordem de despacho) e E4 (eventos). **Homologação**: nenhuma.
- Zero violações observadas é resultado experimental nestas condições, não garantia.

## Resultado em uma linha

Comprovado: o protótipo integrado (fila SQLite transacional + lease + fencing + inbox/outbox duráveis + ledger com intenção/confirmação/compensação + envelope assinado com rotação e revogação) passou sem violação por crash real em 4 pontos, kill -9, partição, cancelamento, reinício, ACK perdido e transporte que perde, duplica e reordena. Negativo: nenhuma alternativa testada reduziu espera máxima **e** makespan sem perder parte do ganho de prazo do EDF+envelhecimento. Achado novo: no git, reescrever a fila inteira custa quase os mesmos bytes que acrescentar uma linha; o que pesa é conflito e leitura pela API, e aí um arquivo por tarefa vence.

## 1 · Protótipo integrado (`proto/dq.py`)

- **Autoridade separada do transporte.** O transporte só entrega bytes. A fila calcula o id da mensagem (SHA-256), deduplica na inbox e decide apenas pela `TrustStore`: chave Ed25519 com `key_id`, dono, data de início, aposentadoria (rotação) e revogação; escopo por (emissor, projeto); aprovação humana assinada para ampliar escopo; incerteza > 20% vira revisão humana. Tarefa em revisão nunca é reivindicada.
- **Fila:** `BEGIN IMMEDIATE` + `UPDATE … RETURNING`; token de fencing sobe a cada reivindicação; conclusão exige token atual; cancelamento é lápide que sobe o token e marca compensação.
- **Efeito externo (simulado):** `record_intent` (no ledger, condicionado ao token) → efeito no destino com chave idempotente → `complete` (conclui, confirma no ledger e grava na outbox na mesma transação). `reconcile` expira leases, confirma intenções cujo efeito existe, descarta intenções sem efeito e compensa o que foi cancelado. ACK pela outbox é pelo menos uma vez; o consumidor deduplica por `seq`.
- **Interfaces Ledger/Oracle** imitam os nomes do produto (`record_intent`, `confirm_applied`, `reconcile_resources`, `prepare_compensation`, invariantes), mas **não há integração real** com o código do produto.

### Testes (`tests/test_distributio002.py`, 15, todos passam)
Replay e duplicata de transporte; ACK perdido reentregue uma vez por `seq`; crash depois do efeito e antes da conclusão + reinício do banco; crash depois do commit; intenção sem efeito descartada; trabalhador particionado volta com token velho (recusado, efeito ignorado pelo destino); duas reivindicações simultâneas (uma vence); cancelamento antes e depois do efeito (compensado); revisão velha, conflito de chave idempotente e nova revisão depois do início (recusadas); rotação (antigo vale para o que foi emitido antes, chave aposentada recusada depois, chave nova não vale antes do início); revogação; chave de outro emissor; escopo (sem aprovação → revisão, aprovação válida → aceita, aprovação forjada → revisão, projeto errado → recusa, incerteza 35% → revisão); adulteração, ciclo de delegação, destinatário errado e JSON inválido.

### P1 · crash real (`scripts/p1_crash_run.py`, `data/p1_crash.json`)

3 execuções × 600 tarefas, 6 processos, crash por `os._exit` antes da intenção (2%), entre intenção e efeito (3%), entre efeito e conclusão (4%) e depois da conclusão (2%), kill -9 aleatório, um trabalhador que some por 2,5 leases, 12 cancelamentos no meio, fechamento e reabertura do banco, ACKs com 30% de perda. Transporte de entrada: 10% perda, 15% duplicação, ordem embaralhada, reenvio do que não teve ACK.

| Semente | saídas de processo (crash+kill) | entregas / duplicatas / perdas no transporte | concluídas + canceladas | efeitos com token velho | controle sem chave idempotente | violações |
|---|---|---|---|---|---|---|
| 1 | 78 (9 kill -9) | 689 / 89 / 76 | 588 + 12 | 47 | 39 duplicados | 0 |
| 2 | 39 (3 kill -9) | 684 / 84 / 58 | 588 + 12 | 14 | 3 duplicados | 0 |
| 3 | 115 (22 kill -9) | 695 / 95 / 67 | 588 + 12 | 64 | 53 duplicados | 0 |

Violações verificadas pelo oráculo: conclusão sem efeito, mais de um efeito por chave, efeito cancelado sem compensação, dois resultados para a mesma tarefa, intenção pendurada no ledger e `integrity_check`. Todas zero. Tentativas por tarefa: máximo 3. ACKs: 606–609 entregues sem duplicata no consumidor; 2 continuaram pendentes na outbox ao fim das 5 rodadas de entrega (ficam para a próxima, pelo menos uma vez). Tempo: 7,7–16,3 s por execução.

Limite honesto: o destino é uma tabela no mesmo arquivo SQLite, em transação separada. Um destino real precisa oferecer a mesma semântica de chave idempotente ou uma consulta “já aplicou esta chave?”; sem isso, o protótipo volta a ser “pelo menos uma vez” com duplicatas (é o que mostra o controle).

## 2 · Ordem de despacho (E2, simulação; `scripts/e2_sched_sim.py`, `data/e2_summary.csv`)

32 sementes × 7 cenários × 7 políticas × 2 qualidades de previsão de tamanho, 240 tarefas. Mediana de prazos perdidos:

| Cenário | FIFO | EDF+env 0,5 | EDF+env 1,0 | EDF+guarda 250 | LSF | EDF+reserva grandes |
|---|---|---|---|---|---|---|
| base | 86 | **11,5** | 18,5 | 18 | 18,5 / 24,5* | 13 |
| local fora do ar | 148 | **58,5** | 81 | 91,5 | 85,5 / 93* | 66,5 |
| nuvem com atraso | 190 | **135** | 148,5 | 143,5 | 151,5 / 162* | 150 |
| rede instável | 131,5 | **42,5** | 53 | 52,5 | 59,5 / 68* | 47 |
| capacidade muda | 142 | **73** | 91 | 94 | 97 / 103,5* | 85 |
| 50% grandes | 174,5 | **118,5** | 133,5 | 134 | 131 / 142,5* | 121 |
| cota de nuvem 1/3 | 155,5 | **127** | 134,5 | 134,5 | 138 / 146,5* | 136 |

\* previsão boa / ruim. As variantes EDF que não usam previsão dão o mesmo resultado com previsão boa ou ruim.

- **EDF + envelhecimento 0,5 continua o melhor em prazo em todos os 7 cenários** (−18,3% a −86,6% contra FIFO).
- **Guarda de starvation (quem espera > 250 ticks passa à frente)** reduz a cauda: no cenário base, espera máx. 524,5 → 501,5, p99 de espera 434,5 → 389, tarefas com espera > 400 de 4 → 2; nuvem com atraso: p99 1.210 → 1.126. Custo: +6,5 a +33 prazos perdidos. Ainda muito melhor que FIFO. É uma troca, não uma vitória.
- **FIFO tem a menor espera máxima e o menor makespan** em todos os cenários (ex.: base 427,5 e 1.394 contra 524,5 e 1.480 do EDF). Nenhuma alternativa testada reduziu espera máxima e makespan sem perder parte do ganho de prazo. **Resultado negativo.**
- **Tarefas grandes:** todas as variantes EDF perdem um pouco mais de prazos de tarefas grandes que FIFO (base 7 contra 6; nuvem com atraso 42,5 contra 36). Reservar o agente local mais rápido para grandes **piorou** (base 10,5) e aumentou a espera máxima. **Negativo.**
- **LSF (folga estimada)** depende da previsão de tamanho e piora com previsão ruim (base 18,5 → 24,5); nunca superou o EDF sem previsão.
- Justiça de Jain 0,965–0,995 em todas; mensagens iguais entre políticas de ordem (a ordem não custa mensagem).
- Recomendação: manter EDF + envelhecimento 0,5 como padrão; oferecer a guarda de 250 como opção para quem preferir limitar a cauda; não usar previsão de tamanho para ordenar.

## 3 · Transporte e eventos

### P4 · bytes de git (físico, local `file://`, 200 mudanças numa fila de 160 tarefas; `data/p4_git_transport.csv`)

| Formato | bytes por push (mediana) | total 200 pushes | push (ms, mediana) | tamanho final |
|---|---|---|---|---|
| tabela inteira reescrita (como hoje) | 495 | 99.360 | 29 | 18.918 |
| log só de acréscimo (JSONL) | 506,5 | 101.619 | 29 | 33.200 |
| um arquivo por tarefa | 558 | 113.087 | 30 | 17.890 |

No git, reescrever a tabela inteira **não** custa mais bytes: o push manda só o delta. A estimativa de “~33,5 MB por execução” da DISTRIBUTIO 001 vale para quem lê ou grava o arquivo inteiro (API de conteúdo), não para `git push`. O `git fetch` local não informou bytes recebidos (coluna em zero; não medido).

### P4b · conflito entre dois escritores (físico, local, 60 rodadas, tarefas sempre diferentes; `data/p4b_rebase_conflicts.csv`)

| Formato | push recusado (CAS) | conflito no `pull --rebase` |
|---|---|---|
| tabela inteira | 60/60 | 3/60 (exatamente as 3 rodadas com linhas vizinhas) |
| log de acréscimo | 60/60 | **60/60** |
| log com `merge=union` | 60/60 | 0/60 (280 linhas, nenhuma duplicada) |
| um arquivo por tarefa | 60/60 | **0/60** |

O CAS do git recusa o segundo push sempre (é o que dá exclusividade). O que muda é se o perdedor consegue reaplicar sozinho. **Log de acréscimo sem driver de merge é o pior formato** (todo empate vira conflito manual); com `merge=union` resolve, mas a ordem das linhas deixa de ser confiável e o leitor precisa ordenar por sequência. Um arquivo por tarefa não teve conflito.

### E4 · eventos + reconciliação (simulação, 200 dias, ~6 mudanças/dia, 5% perda, 5% duplicação, atraso até 10 min; `data/e4_summary.csv`)

| Modo | nunca vistas | duplicatas aplicadas | atraso p50 / p95 / p99 (min) | chamadas/dia | KB lidos/dia |
|---|---|---|---|---|---|
| consulta 60 min, arquivo inteiro | 0 | 0 | 30,1 / 56,9 / 59,4 | 24 | 1.699 |
| consulta 60 min, incremental | 0 | 0 | 30,1 / 56,9 / 59,4 | 24 | 5,4 |
| só eventos | **58** | **55** | 4,9 / 9,5 / 9,9 | 6 | 0,7 |
| eventos + dedupe | **58** | 0 | 4,9 / 9,5 / 9,9 | 6 | 0,7 |
| eventos + dedupe + buraco na sequência | 0 | 0 | 5,2 / 10,0 / 440 | 6,3 | 0,8 |
| idem + reconciliação incremental 60 min | 0 | 0 | 4,7 / 9,9 / 46,1 | 30,7 | 5,6 |
| idem + reconciliação 1×/dia | 0 | 0 | 5,1 / 10,0 / 348 | 7,3 | 1,0 |

- Ler o arquivo inteiro a cada consulta lê ~315× mais bytes que a leitura incremental (cresce com o histórico); o atraso é o mesmo.
- Detecção de buraco pela sequência recupera perdas no meio, mas **não** detecta a perda do último evento antes de um silêncio (cauda p99 de 440 min). A reconciliação periódica fecha essa cauda; o intervalo dela define o p99.
- Inbox com dedupe zera duplicatas aplicadas sem custo de chamada.

## 4 · Integração alpha.3/Windows e rollback

Ver `NEXT_IMPLEMENTATION_INSTRUCTIONS.md`. Nada foi testado em Windows nem na alpha.3. Pontos que precisam de medição local antes de qualquer decisão: comportamento de `BEGIN IMMEDIATE`/WAL com antivírus e caminhos de rede no Windows, `os._exit`/kill equivalentes (TerminateProcess), relógio para leases (usar monotônico), e disponibilidade da biblioteca `cryptography` no empacotamento do desktop.

## Limitações

- Destino externo, ledger e oráculo são simulados; nenhuma integração com o Resource Ledger ou o Invariant Oracle reais.
- P1 e P4 são de um container Linux; números absolutos não se transferem para o host do Maxx. P4/P4b usam git local, sem GitHub nem rede.
- E2 e E4 são simulações simplificadas; atrasos e perdas são modelos.
- Nenhuma medição de tokens.

## Arquivos

`proto/dq.py`, `tests/test_distributio002.py`, `scripts/` (P1, E2, P4, P4b, E4), `data/`, `CHECKPOINTS.md`, `NEXT_IMPLEMENTATION_INSTRUCTIONS.md`, `STATUS_AGENTE.md`, `HANDOFF_AGENTE.md`.
