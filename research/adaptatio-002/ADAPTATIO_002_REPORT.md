# ADAPTATIO 002 — EDF com envelhecimento sob teste físico, fallback e previsões adversas

Fila: DUET-010 (padrão PROBATIO). Base: `research/cloud/governantia-002` @ f5ce4e0 (alpha.2 89f3b4f na origem). Executor: claude-duet, contêiner Linux da nuvem, 4 vCPUs Intel Xeon 2,3 GHz, Python 3.13.
**alpha.3 indisponível: nenhuma compatibilidade com a alpha.3 é declarada.** Nada medido no Windows ou no macOS; nenhum número de CPU daqui vale para o Windows.

## Resultado em poucas linhas
1. **Medição física (Linux):** o modelo de contenção suposto na GOVERNANTIA 002 (lentidão = carga/capacidade acima da capacidade) tem a forma certa, mas é otimista: neste contêiner a lentidão começa antes, a capacidade efetiva é ~3,4 de 4 vCPUs, e o erro do modelo fica entre +6% e +23% (carga 5: medido 1,54×, modelo 1,25×).
2. **Ensaio físico com processos reais (84 rodadas):** o despachante recomendado (`gov_rec`: EDF 0,5 + trava de CPU + calibração + defesa de prazo) perdeu menos prazos que o EDF 0,5 em **17 de 21** pares e que a FIFO em todos os cenários. Base com previsão boa: 0 contra 6 (EDF) e 24 (FIFO). CPU apertada: 21–22 contra 36–38 e 50. Custo: espera máxima maior (base 314 contra 277) e makespan até +22% com previsão ruim.
3. **Fallback determinístico funciona:** com 30% de previsões NaN e 10% de falhas do preditor, nenhuma rodada parou ou duplicou tarefa e o resultado ficou igual ao do EDF 0,5 (5 contra 4 prazos perdidos), que é o comportamento de rollback.
4. **Defeito encontrado:** a regra "despacha sempre se a CPU estiver vazia" não impede espera infinita. Um fluxo contínuo de tarefas leves mantém a CPU ocupada e uma tarefa pesada nunca começa (teste `test_starvation_defect_without_reservation`).
5. **Correção e reteste:** a reserva da cabeça da fila resolve a espera infinita no teste, mas **com limiar 250 piorou os prazos no ensaio físico** (CPU apertada 41–46 contra 21–22). Na simulação, limiar 1000 tem custo zero (1.728 pares idênticos); no reteste físico ficou inconclusivo. A correção fica no código com limiar 1000, mas o limiar não está fechado.

## O que foi feito, por tipo de evidência
| Item | Tipo | Onde |
|---|---|---|
| Protótipo `proto/adaptive_dispatch.py` (sem dependências) | código | `proto/` |
| 15 testes (fallback, determinismo, trava de CPU, espera infinita, calibração, orçamento com fuzz de 20.000 casos, recuperação de estado) | teste unitário | `tests/` |
| P1: contenção de CPU com 1–8 processos e misturas de 3 vagas | **medição física, Linux** | `data/p1_*` |
| P2: despachante real disparando processos reais, 60 rodadas | **medição física, Linux** | `data/p2_physical_*` |
| P2b/P2c: mesmo ensaio com a correção de reserva (250: 18 rodadas; 1000: 6 rodadas) | **medição física, Linux** | `data/p2b_*`, `data/p2c_*`, `data/p2_all_*` |
| P3: o mesmo código no mundo simulado da GOVERNANTIA 002, 32 sementes | simulação | `data/p3_*` |
| Patch para `src/` atrás de bandeira desligada + regressão da suíte principal | validação de patch (não integrada) | `patches/`, `data/regression_*` |
| Agentes reais, alpha.3, Windows, auditoria independente, homologação | **não feito** | — |

## P1 — contenção física de CPU
Cada processo queima ~1 s de CPU. Lentidão = tempo de parede ÷ mediana do processo sozinho. 3 repetições.

| carga (processos) | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| medido (mediana) | 1,00 | 1,13 | 1,01 | 1,17 | 1,54 | 1,80 | 1,96 | 2,12 |
| modelo GOVERNANTIA | 1,00 | 1,00 | 1,00 | 1,00 | 1,25 | 1,50 | 1,75 | 2,00 |

Misturas das 3 vagas locais (tarefa grande = 2 processos): 3 leves 1,15×; 1 grande + 2 leves 1,59×; 2 grandes + 1 leve 1,41×; 3 grandes 1,73×. A variação entre repetições é grande (até 2,0× com carga 3), típico de VM compartilhada. Ajuste usado em P3: capacidade efetiva = 0,85 × vCPUs.
Critério da GOVERNANTIA 002 ("se 2 tarefas grandes simultâneas custarem menos de 20%, a trava perde valor"): aqui carga 4 custou 17%, carga 5 custou 54%. No Linux a trava tem valor; **no Windows continua sem medição**.

## P2 — ensaio físico do despachante
3 vagas locais, 60 tarefas por rodada, unidade = 10 ms de CPU, prazos em tempo de parede. Medianas de 3 sementes; só trabalho honesto.

| cenário | previsão | FIFO | EDF 0,5 | gov_rec | gov_rec com reserva 250 |
|---|---|---:|---:|---:|---:|
| base (4 CPUs) | boa | 24 | 6 | **0** | 7 |
| base | ruim | 28 | **7** | 8 | **5** |
| base | quebrada | — | **4** | 5 | — |
| CPU apertada (2 CPUs) | boa | 50 | 38 | **22** | 41 |
| CPU apertada | ruim | 50 | 36 | **21** | 46 |
| mentira de tamanho | boa | 41 | 35 | **24** | 40 |
| mentira de tamanho | ruim | 41 | 43 | **29** | 30 |

- Pareado gov_rec contra EDF 0,5: menos prazos perdidos em 17, mais em 3, empate em 1.
- Fração do tempo com mais processos que CPUs: EDF 0,65–0,96; gov_rec 0,00–0,58. Com previsão boa a trava zera a sobrecarga.
- Espera máxima e makespan pioram com gov_rec (base boa: 314 contra 277; base ruim: makespan 1.007 contra 825).
- 84 rodadas físicas (P2 + P2b + P2c): 0 tarefas perdidas, 0 duplicadas.
- Ressalva: as rodadas 5 a 8 da semente 1 rodaram enquanto eu executava os testes unitários (~25 s de uma CPU); P2 usou o código antes da correção de reserva.

## Defeito, correção e reteste (ciclo PROBATIO)
- **Defeito:** com a trava de CPU, a tarefa pesada só passa quando a CPU esvazia. Num fluxo contínuo de leves, isso nunca acontece. Reproduzido em teste determinístico: 8.000 ticks sem a pesada começar.
- **Correção:** `reserve_after`: quando a primeira tarefa na ordem EDF está barrada só pela trava e já esperou esse tempo, nada atrás dela começa localmente até a carga baixar. No mesmo teste a pesada começa em 3.291 (assim que o envelhecimento a põe na frente).
- **Reteste físico:** com limiar 250 a correção custou prazos no cenário de CPU apertada (ver tabela). Pareado contra gov_rec sem reserva: melhor em 7, pior em 9, empate em 2. Contra o EDF 0,5 ainda ganha (11 contra 6).
- **P3 e P2c:** ver seção seguinte. O limiar padrão do protótipo passou para 1000; o físico ainda não confirma que é inofensivo.

## P3 — simulação (mesmo código, mundo GOVERNANTIA 002)
8.640 rodadas: 32 sementes × 9 cenários × 3 tipos de previsão × 2 modelos de contenção × 5 políticas. O código de ordenação, trava, calibração e fallback é **o mesmo** do ensaio físico (`proto/adaptive_dispatch.py`), dentro do mundo da GOVERNANTIA 002 (3 locais + 3 na nuvem, cotas, orçamento). Novo cenário `adv_adaptive`: o projeto 2 é honesto nos primeiros 40% das tarefas e depois manda tarefas grandes declaradas pequenas, para enganar a calibração.

Medianas de prazos perdidos (todas as combinações):

| política | contenção suposta | contenção medida (0,85×) | previsão boa / ruim / quebrada |
|---|---:|---:|---|
| FIFO | 151 | 161 | 156 / 156 / 156 |
| EDF 0,5 (rollback) | 80 | 90,5 | 86 / 86 / 85,5 |
| gov_rec sem reserva | **62** | **75** | 62 / 68 / 78 |
| gov_rec reserva 250 | 67 | 78,5 | 68 / 71,5 / 80 |
| gov_rec reserva 1000 | **62** | **75** | 62 / 68 / 78 |

- Pareado contra o EDF 0,5: gov_rec (sem reserva ou com 1000) perdeu menos prazos em 1.496 de 1.728 pares, mais em 191, empatou em 41. Com reserva 250: 1.465 / 216 / 47.
- **Reserva 1000 contra sem reserva: idêntico em 1.728 de 1.728 pares.** Reserva 250 contra sem reserva: pior em 727, melhor em 239. Conclusão da simulação: a reserva com limiar 1000 garante espera limitada (teste) sem custo neste mundo; 250 é cedo demais.
- O ganho do gov_rec sobrevive ao modelo de contenção medido (75 contra 90,5 do EDF) e a todos os 9 cenários, inclusive o adversário adaptativo (72 contra 81,5) e o combinado (158,5 contra 175,5).
- Previsão quebrada: o gov_rec cai para o comportamento do EDF nas tarefas afetadas e ainda fica à frente (78 contra 85,5).
- Starvation (espera > 400) e espera máxima: gov_rec abaixo do EDF 0,5 nos dois modelos (starved 25 contra 43; 36,5 contra 55). Justiça de Jain 0,97–0,98 em todos.
- Orçamento: 0 estouros em 8.640 rodadas; 0 rodadas incompletas.

**Reteste físico com reserva 1000 (P2c, CPU apertada, 6 rodadas):** prazos perdidos por semente 55/39/12 (boa) e 40/27/39 (ruim), contra 33/21/22 e 39/17/21 sem reserva e 56/38/35 e 56/36/33 do EDF 0,5. Ficou entre os dois e **não confirma** o "custo zero" da simulação. A variação entre sementes do mesmo braço vai de 6 a 47 na reserva 250, então 3 sementes não bastam para fechar. Resultado tratado como **inconclusivo**, não como aprovado.

## Critérios de aceitação propostos e situação
| critério | situação |
|---|---|
| Nenhuma tarefa perdida ou duplicada em ensaio físico | **passou**: 84/84 rodadas |
| Previsão inválida ou preditor fora do ar não para a fila e cai no comportamento de rollback | **passou**: testes + 6 rodadas físicas |
| Mesma entrada, mesma ordem | **passou**: 30 embaralhamentos |
| Orçamento nunca excedido | **passou** no fuzz (20.000 casos) e em P3 |
| Nenhuma espera infinita com a trava de CPU | **passou só com a reserva** (teste determinístico); sem ela, falha |
| Reserva não piora prazos | simulação: **passou** com 1000 (0 de 1.728 pares piores), **falhou** com 250; físico: **inconclusivo** |
| gov_rec perde menos prazos que o EDF 0,5 em ≥ 75% dos pares físicos | **passou** sem reserva (17/21 = 81%); com reserva 250, 11/18 = 61%, **não passou** |
| Bandeira desligada não muda nada; suíte principal sem regressão | **passou**: mesmas 2 falhas antigas com e sem patch (ambiente), 1.157 → 1.173 testes aprovados |
| Medição de CPU no Windows | **não feita** |
| Homologação na alpha.3 | **bloqueada**: alpha.3 indisponível |

Taxa de aprovação dos testes: 15/15 no protótipo, 16/16 no patch (reserva padrão 1000), 1.173 aprovados e 2 falhas preexistentes na suíte principal com o patch.

## Limitações
- Linux de nuvem com vizinhos ruidosos; 3 sementes físicas por célula. Processos queimadores não são sessões do Claude Code ou do Codex (que esperam rede e disco).
- Sem agentes de nuvem no ensaio físico (só 3 vagas locais); nuvem, cota e orçamento só na simulação.
- Pesos 1 e 2 fixos; limiares não otimizados.
- Os testes da suíte principal que acessam OpenRouter foram ignorados na comparação (a primeira execução tentou conectar e o proxy recusou; nenhuma chamada paga, nenhuma chave usada).

## Nível de preparação
**Pronto para integração experimental em modo sombra**, atrás da bandeira desligada: calcula e registra a ordem, sem despachar. **Não pronto para ligar por padrão** até (1) medir contenção e repetir o P2 no Windows e (2) fechar o limiar da reserva com mais sementes físicas. Não homologado; não promover automaticamente.

## Rollback
`AI_COORDINATOR_SCHEDULER=off` (padrão) ou `edf_a05`. Para remover o código: `git apply -R patches/0001-adaptive-dispatch-flag-off.patch` (verificado). Nenhum dado a migrar.

## Tempo
RUNNING às 17:17Z; relatório publicado às ~18:12Z (cerca de 10 min acima dos 45 min, gastos esperando a simulação P3 terminar, que só grava no fim). Tempo não foi preenchido artificialmente.
