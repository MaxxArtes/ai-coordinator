# GOVERNANTIA 002: EDF com governança (envelhecimento, tarefas grandes, previsões ruins, CPU e orçamento)

Fila: DUET-007. Base: `research/cloud/distributio-002` (que parte de alpha.2, 89f3b4f). Executor: claude-duet, contêiner Linux de 4 CPUs.
Natureza: **simulação com relógio virtual**, 32 sementes fixas. Nenhuma medição física de CPU, nenhuma homologação; nada validado na alpha.3, no Windows ou no macOS. Nenhum arquivo de `src/`, main, runtime, MCP, agendamentos ou percentuais oficiais foi tocado.

## Resultado em uma linha
A combinação recomendada (EDF com envelhecimento 0,5 + calibração das previsões por projeto + trava de CPU local + defesa contra prazos impossíveis e projetos que passam do dobro da sua parte) venceu o EDF da DISTRIBUTIO 001/002 em **498 de 512** rodadas pareadas, cortou de 27% a 66% dos prazos perdidos de trabalho honesto, reduziu starvation e espera máxima, e nunca estourou o orçamento. **Parte negativa:** o envelhecimento maior para tarefas grandes e o ritmo de gasto do orçamento pioraram os prazos e ficaram de fora. **Ressalva central:** quase todo o ganho vem da trava de CPU, e o efeito de CPU vem de um modelo de contenção que eu supus, não medi.

## Modelo (`scripts/sched.py`)
- Mesmos 6 agentes da DISTRIBUTIO 001/002: 3 locais (velocidades 1,0; 0,8; 0,6) e 3 na nuvem (custo por tick, atraso de partida, cota).
- **Novo:** CPU local compartilhada. Tarefa pequena pesa 1 e grande pesa 2; capacidade 4 (ou 2 no cenário apertado). Acima da capacidade, todas as tarefas locais ficam proporcionalmente mais lentas.
- **Novo:** orçamento de custo por agente de nuvem, **limite rígido para todas as políticas** (invariante de segurança): nenhuma começa o que o orçamento não cobre pelo tamanho que acredita, e uma tarefa que se revela maior é interrompida e volta à fila antes de passar do limite.
- **Novo:** previsão de tamanho boa (±10%) ou ruim (×0,3 a ×3), mais erro sistemático por projeto e projetos adversários.
- Cenários: base, 50% grandes, viés (projeto 1 subestima 3×), CPU apertada, enxurrada de 80 tarefas com prazo impossível (projeto 9), mentira de tamanho (projeto 2 declara pequeno e manda grande), orçamento apertado, e combinado.
- Métricas só sobre trabalho honesto: prazos perdidos, prazos perdidos de grandes, espera p50/p99/máxima, espera p95 das grandes, starvation (espera > 400), throughput, makespan, justiça de Jain, ticks com CPU acima da capacidade, estouros de orçamento.

## Componentes testados no braço `gov`
| componente | o que faz |
|---|---|
| `cpu` | não despacha para agente local se a soma de pesos passaria da capacidade (exceto se a CPU estiver vazia) |
| `calib` | corrige a previsão pela média móvel de real/estimado de cada projeto |
| `share` | não acredita em prazo mais curto que 2× o trabalho + 60; projeto acima do dobro da sua parte justa espera mais |
| `bigfair` | tarefas grandes envelhecem mais rápido (fator √(tamanho/15)) |
| `pace` | nuvem gastando à frente do tempo só aceita tarefa que já espera há mais de 250 ticks |

## E1: comparação e ablação (5.120 rodadas, `data/e1_summary.csv`)
Removendo um componente por vez do `gov` completo:
- **sem `cpu`:** o pior em todos os cenários (base, previsão boa: 8,5 → 48 prazos perdidos; CPU apertada: 72,5 → 112).
- **sem `bigfair`:** **melhora** os prazos (base com previsão ruim: 24,5 → 11; prazo impossível: 77,5 → 40,5; CPU apertada: 72,5 → 37) e piora um pouco a espera das grandes (p95 444,5 → 508 no base). Negativo para o `bigfair`.
- **sem `pace`:** no orçamento apertado, **melhora** os prazos (73,5 → 31,5) e piora a cauda de espera (p99 638 → 779,5). Negativo para o `pace`.
- **sem `calib`:** piora quando o erro é sistemático (viés, previsão boa: 9,5 → 28) e na mentira de tamanho deixa a CPU acima da capacidade 3× mais vezes.
- **sem `share`:** pequeno no geral; piora com previsão ruim (base 24,5 → 33).

## E2: a combinação recomendada (`gov_rec` = cpu + calib + share; 3.072 rodadas, `data/e2_summary.csv`)
Medianas de prazos perdidos (trabalho honesto), previsão boa / ruim:

| cenário | FIFO | EDF 0,5 (DIST. 001) | EDF + guarda 250 (DIST. 002) | gov_rec |
|---|---:|---:|---:|---:|
| base | 112,5 | 25 | 38 | **8,5 / 11** |
| 50% grandes | 184 | 133,5 | 146,5 | **110 / 123,5** |
| viés de previsão | 112,5 | 25 | 38 | **8,5 / 11** |
| CPU apertada | 158,5 | 80,5 | 97 | **37 / 53** |
| prazos impossíveis | 144,5 | 91 | 101,5 | **40,5 / 57,5** |
| mentira de tamanho | 152 | 109,5 | 118 | **80 / 88,5** |
| orçamento apertado | 120 | 45,5 | 58,5 | **23 / 26** |
| combinado | 176,5 | 167 | 164,5 | **136 / 138** |

- **Pareado contra o EDF 0,5:** gov_rec perdeu menos prazos em 498 rodadas, mais em 12, empatou em 2.
- **Starvation e espera:** base 11 → 5 tarefas com espera > 400, espera máxima 873 → 616, throughput 13,2 → 15,6 por 100 ticks. Diferente da DISTRIBUTIO 002, aqui a espera máxima também fica abaixo da FIFO em 6 de 8 cenários (base 705,5 → 616); a exceção é a mentira de tamanho (2.004 → 2.147,5) e o 50% grandes com previsão ruim. Isso só vale neste modelo com contenção de CPU, que a DISTRIBUTIO 002 não tinha.
- **Justiça:** Jain fica em 0,97 a 0,996 em 6 cenários, mas cai para 0,84 a 0,91 na mentira de tamanho e no combinado, porque a regra de parte justa também atrasa as tarefas honestas do projeto que mente. É uma troca a revisar.
- **Orçamento:** 0 estouros em todas as 8.192 rodadas das duas experiências.
- **Só a trava de CPU** (`gov_cpu_only`) já iguala o gov_rec em 4 cenários; calibração e defesa de prazo fazem a diferença no viés, na mentira de tamanho e no combinado.

## Limitações
- O modelo de contenção (lentidão proporcional acima da capacidade, pesos 1 e 2) é uma suposição. Precisa de medição física com processos reais do Claude Code e do Codex numa máquina Windows antes de valer como resultado.
- Os números absolutos não são comparáveis com os da DISTRIBUTIO 002, porque o modelo mudou (CPU e orçamento). A comparação vale dentro deste modelo.
- Adversários fixos (enxurrada e mentira de tamanho), não adaptativos. O orçamento usa uma janela fixa de 1.500 ticks.
- Pesos e limiares (2× o trabalho + 60, dobro da parte justa, 400 de penalidade) não foram otimizados; foram escolhidos uma vez e não ajustados depois de ver os resultados.

## Recomendação
Implementar, atrás de bandeira e com revisão humana, nesta ordem: (1) trava de CPU local; (2) calibração por projeto; (3) desconfiança de prazos impossíveis e limite a projetos acima do dobro da parte justa. Não implementar o envelhecimento maior para grandes nem o ritmo de gasto. Antes de virar padrão, medir a contenção real de CPU (ver `NEXT_IMPLEMENTATION_INSTRUCTIONS.md`).
