# INTELLIGENTIA 001 — tokens, memória coletiva e inteligência adaptativa

Campanha experimental em nuvem, 2026-12-15. Ramo `research/cloud/intelligentia-001`.
Pesos do pedido: tokens 40%, memória coletiva 45%, inteligência adaptativa 35%.

## 0. Avisos que mudam a leitura

- **O brief chegou cortado.** A seção 7 (metodologia) termina em "- Sement…". Assumi o rigor usual: sementes fixas, repetições, intervalos de confiança pareados e resultados negativos registrados. Se a lista original tinha outros itens, eles não foram aplicados.
- **alpha.3 não existe no remoto.** Verifiquei os 66 refs de `MaxxArtes/ai-coordinator`. A versão mais nova disponível é `feature/core-evolution-001 @ 89f3b4f` (0.7.0a2, alpha.2). Tudo foi feito sobre ela. Não tenho acesso à alpha.3 local, então **não foi possível medir a diferença alpha.2 → alpha.3**; isso fica para homologação.
- **VERITAS e REALIS não estão no repositório** (só são citadas nos relatórios de CORRECTIO). Marcadas como "não disponíveis".
- **Tokens são estimativas.** O download do tokenizador (`tiktoken`) foi bloqueado pelo proxy e não houve chamada a modelo (sem API paga). As estimativas usam uma calibração bytes→tokens ajustada sobre a **telemetria real** da EFFICIENCY 002 (Claude Code 2.1.345, 78 pares, R² 0,919). Nenhuma redução de bytes aparece aqui como redução comprovada de tokens.
- **Nenhuma alteração em `src/`, `main`, instalações operacionais ou ramos auditados.** Percentual oficial (73%) inalterado. Nenhuma credencial real, nenhum gasto.
- Não dupliquei a consolidação da alpha.3 (AGY) nem UNIVERSALIS/NATIVITAS (agente MCP).

## 1. Recuperação das campanhas anteriores (não repetidas)

| Campanha | O que foi reaproveitado |
|---|---|
| EXPLORATIO, COGNITIO, HUMANITAS, MODULARITAS | contexto de arquitetura; nenhum experimento repetido |
| GOVERNANTIA | GV-01/03: FIFO venceu ordenação por previsão com previsões ruins (63 vs 45,5; 62 vs 42); GV-07: prazo+idade venceu com previsor, mas caiu para FIFO e perdeu sem previsor; regra de revisão humana >20% |
| VALIDATIO / CORRECTIO RESEARCH | regras de rigor, critérios de aceite |
| TOKEN / EFFICIENCY 002 | dados reais: braço H +59% (Haiku) e +105% (Sonnet) vs nativo; D (sem ferramentas embutidas) −30%; compactação de bash −49%; leituras de cache explicam 87,4% da diferença E–A |
| CM-02/03 | verificador 0 erros vs mediana de 151 incorretos em cache simples |

## 2. Tokens (peso 40%)

### E0 — reanálise da telemetria real (EFF-002)
- Hipótese: o custo de entrada é dominado pela releitura do prefixo a cada requisição.
- Dados reais: `stream-*.jsonl` de EFF-002 (commit 5a2cbc3), uso deduplicado por id de mensagem.
- Resultado: o prefixo é **85–98% da entrada**. Prefixo por requisição: Haiku A 7.703, H 8.492, I 8.217, D 4.645; Sonnet A 6.879 tokens. Cada requisição extra custa ≈ 11.140 tokens de entrada no Haiku (R² 0,613, n=30).
- Calibração: 2,17 bytes/token + 233 tokens fixos por resultado de ferramenta (R² 0,919, 78 pares). Resultados grandes: mediana 1,87 B/tok.
- **Comprovado (dado real):** o Coordinator gasta mais que o nativo quando adiciona turnos de descoberta/negação de ferramenta. O número de turnos × prefixo é o fator dominante.

### E1 — braços A–E sobre o código real da alpha.2
- Universo: 1.235 fatos extraídos por AST de 44 arquivos de `src/`; oráculo determinístico; 10% de mutação por tarefa (testa validade).
- Desenho: 10 sementes × tamanhos S/M/L (1/3/8 fatos) × 40 tarefas, popularidade Zipf.
- Braços: A nativo (grep + leitura integral), B Coordinator atual (ToolSearch + negação + envelopes, 5 requisições), C recuperação seletiva (mapa de símbolos sempre carregado, faixas compactas, 2 requisições), D B + memória verificada, E C + memória, E_min E com prefixo mínimo; controles D_naive (memória sem sha), C_fixed (janela fixa pequena), E_collide (chave sem tipo).

Tokens estimados por fluxo de 40 tarefas, variação vs A (mediana de 10 sementes):

| Braço | S | M | L | Requisições | Erro servido |
|---|---|---|---|---|---|
| B Coordinator atual | **+0,9%** | −35,4% | −53,5% | 5 | 0 |
| C seletivo | −70,0% | −84,5% | −92,0% | 2 | 0 |
| D memória | −17,2% | −46,2% | −65,5% | 5 | 0 |
| E combinado | −70,0% | −84,7% | −92,3% | 2 | 0 |
| E_min | −82,5% | −90,9% | −95,3% | 2 | 0 |
| D_naive (sem sha) | −18,1% | −47,0% | −65,6% | 5 | **3,5% / 2,75% / 1,16%** |
| C_fixed (janela fixa) | −65,6% | −79,9% | −88,1% | 2–3 | retrabalho 0,28 / 0,57 / 0,94 por tarefa |
| E_collide (chave sem tipo) | −70,0% | −84,7% | −92,3% | 2 | 0 / 0 / **0,28%** |

- Onde o Coordinator gasta mais que o nativo: tarefas pequenas (S), porque os 2 turnos extras de descoberta custam mais que a leitura que economizam. Coerente com o dado real de EFF-002.
- Alavanca dominante: recuperação seletiva com mapa de símbolos carregado de saída (C). A memória sozinha rende pouco porque não tira turnos.
- Tarefas respondidas sem inferência (tudo da memória verificada): S 26,8%, M 8,5%, L 1%.
- Índice de símbolos: 342 ms para construir; recuperação < 0,1 ms.
- Achado de implementação: chaves de memória sem o tipo do fato (`kind`) contaminam entre tipos (9 valores velhos servidos em L). Corrigido com chave `(kind, key)`.
- **Parcial:** os percentuais são estimativas sobre um corpus sintético de perguntas, não medição real com modelo.

## 3. Memória coletiva (peso 45%)

### E2 — estratégias de memória
- 6 agentes: a1–a3 honestos (5% de erro), a4 malicioso (30% de valores envenenados), b1/b2 em outro projeto. 8 sementes × S/M/L × 150 tarefas. Custos: sig/const/class 1, corpo 3, chamadores 4, verificação 0,25.

Tamanho M (mediana):

| Estratégia | Acerto de cache | Leitura errada | Qualidade da tarefa | Custo vs sem memória |
|---|---|---|---|---|
| M0 sem memória | — | — | 0,785 | 0 |
| M1 individual | 0,365 | 13,6% | 0,71 | −36% |
| M2 compartilhada ingênua | 0,51 | 13,9% | 0,70 | −51% |
| M3 compartilhada + sha | 0,50 | 9,05% | 0,747 | −50% |
| **M4 verificada (oráculo + sha)** | 0,425 | **0%** | 0,9425 | −30,5% |
| **M5 hierárquica (M4 + episódica + erro)** | 0,428 | **0%** | **0,949** | −31,4% |
| NC verificada sem sha | — | 4,4% | 0,89 | — |

- Em L, a memória ingênua derruba a qualidade para 0,277; M4/M5 ficam em 0,8875/0,8975.
- Vazamento entre projetos: 0 em todas; negações de ACL contadas (ex.: 302 em M4-L).
- Contradições entre agentes detectadas e bloqueadas (265 em M4-L).
- Escala: consulta p50 0,0033 / 0,0037 / 0,0048 ms com 1k / 10k / 100k entradas; 94 KB / 762 KB / 8,0 MB.
- Reinício: 30 fatos verificados preservados e servidos após reabrir; promoção não confirmada não sobreviveu.

### E2b — governança e o núcleo real da alpha.2
- Ataque de quórum: contar **principais distintos** → 0/20 fatos falsos promovidos; contar afirmações → 20/20 promovidos.
- Contradição entre agentes bloqueia a promoção.
- Núcleo real (`UnifiedKnowledgeCore`): agente não consegue registrar `oracle_verified`, não publica global, não escreve em outro projeto, não aceita a própria observação. Projeto P2 não vê P1. Reabrir recupera as entradas.
- **Lacuna no produto:** `find()` padrão devolve observações **não verificadas** de outro agente (inclusive de um agente malicioso) e devolve as duas versões contraditórias, sem marcar conflito. O núcleo não guarda sha da fonte nem validade temporal (só `source_kind`, `source_id`). O filtro `evidence_levels=[oracle_verified]` resolve, mas não é o padrão.

- **Comprovado (simulação + núcleo real):** memória verificada presa ao sha tem 0% de leitura errada e a melhor qualidade, com economia menor que a ingênua. Sem sha, o erro volta. Quórum só é seguro contando principais.
- Nada não verificado foi promovido automaticamente em nenhum braço aprovado.

## 4. Inteligência adaptativa (peso 35%)

### E3 parte A — fila com previsões em 5 regimes
- 120 jobs, capacidade 12, formas `interleaved` e `short_urgent`, regimes correto/parcial/errado/indisponível/desatualizado, 40 sementes, IC pareado por bootstrap vs FIFO.
- Políticas: FIFO, SJF por previsão, prazo+idade (sem previsão), híbrido global (calibração MAPE com histerese; usa SJF se confiável, senão prazo+idade), híbrido sem histerese, híbrido por ranking, híbrido por folga por classe.

Δ de jobs no prazo vs FIFO (mediana):

| Regime | SJF | Prazo+idade | Híbrido | Híbrido ranking |
|---|---|---|---|---|
| interleaved correto | +34,5 | +7 | +34,5 | — |
| interleaved errado | +3,5 | +7 | +5,5 [1; 11] | +7,5 |
| interleaved indisponível | 0 | +7 | +7 | +7 |
| interleaved desatualizado | +35 | — | +28,5 | +35 |
| short_urgent correto | +59,5 | +28,5 | +59,5 | — |
| short_urgent errado | +8 | +28,5 | +26 | +25 |
| short_urgent indisponível | — | +28,5 | +28,5 (40/40 vitórias) | +28,5 |
| short_urgent desatualizado | +43 | +27 | +36 | +40 |

- **Comprovado:** o híbrido com retorno automático a uma estratégia determinística sem previsão corrige a fraqueza do GV-07 (que caía para FIFO quando faltava previsor) e limita o dano com previsões erradas.
- Calibração por ranking foi melhor com previsões desatualizadas.
- **Negativos:** híbrido por folga por classe perdeu até com previsões corretas (−2,5); histerese quase não mudou nada (2 vs 2,6 trocas). SJF piora a justiça para jobs grandes (ex.: short_urgent desatualizado, jobs grandes no prazo 0,044 vs 0,104 no FIFO).
- Invariantes: 0 violações de capacidade, permissão e hash de objetivo em todos os braços. Revisão humana marcada para 120 jobs no regime parcial (incerteza declarada >20%).

### E3 parte B — seleção de agentes com mudança de ambiente
- 400 tarefas; o melhor agente de edição degrada em t=200; 40 sementes.
- Sucessos (mediana): round-robin 287,5; guloso 305; ε-guloso 313; **híbrido com Page-Hinkley 313,5** (+7,5 [0,5; 16] vs guloso); oráculo 336.
- Detecção da mudança em 37/40 rodadas, atraso mediano de 23 tarefas, 2,27 retornos ao determinístico por rodada. 0 violações de permissão.

## 5. Integração, ablação e controles negativos (E4)

- Fatorial completo de MEM / SEL / LEARN / SKIP (SKIP exige MEM), 10 sementes × 300 tarefas × 3 fatos, agente contaminador (60%) e mudança de ambiente em t=150.

| Configuração | Tokens (est.) | Acurácia | Erro propagado |
|---|---|---|---|
| nenhum | 0 | 0,834 | — |
| só SEL | −77% | — | — |
| só MEM | −18,3% | 0,948 | 0 |
| só LEARN | — | 0,901 | — |
| MEM + SKIP | −24,3% | — | 0 |
| **tudo ligado** | **−79,5%** | **0,971** | **0** |
| NC memória não verificada | −83,2% | 0,919 | 383 |
| NC memória sem sha | — | 0,836 (0,942 → 0,834 → 0,732 por janela) | 1.199 |
| NC aprendizado sem retorno | — | 0,965 | — |
| NC sem verificação, sem sha, sem retorno | −84,5% | **0,742 (abaixo do baseline)** | — |

- Ganhos **subaditivos**: tokens −79,5% juntos vs −101% somando isolados; acurácia +13,7 pp juntos vs +18,2 pp somando.
- Leave-one-out: tirar SEL custa +55,2 pp de tokens; tirar MEM+SKIP custa −6,9 pp de acurácia; tirar LEARN −2,2 pp; tirar SKIP +2,3 pp de tokens.
- Efeitos negativos observados: propagação de erro e degradação progressiva com memória não verificada ou sem sha; acúmulo de entradas velhas (~45 no fim) que ficam guardadas mas não são servidas quando o sha é checado; a versão "mais barata" (NC) é a mais errada.

## 6. Resumo por grau de prova

**Comprovado**
- Turnos extras × prefixo explicam por que o Coordinator gasta mais que o nativo (dado real EFF-002).
- Memória verificada presa ao sha: 0% de leitura errada; sem sha o erro volta.
- Quórum por principais resiste a envenenamento; por afirmações não.
- Híbrido adaptativo com retorno ao determinístico vence FIFO em todos os regimes testados e nunca viola invariantes.
- O núcleo da alpha.2 devolve observações não verificadas e contraditórias no `find()` padrão.

**Parcial**
- Percentuais de tokens (são estimativas calibradas, não medição com modelo).
- Seleção de agentes com detecção de mudança (ganho pequeno, IC perto de zero).

**Negativo**
- Híbrido por folga por classe; histerese sem efeito; SJF injusto com jobs grandes; janela fixa gera retrabalho; chaves sem tipo contaminam; combinações subaditivas.

## 7. Precisa de homologação
- Medir tokens reais com o modelo (Claude Code, sem API paga) nos braços A/B/C/E.
- Repetir E1/E2b na alpha.3 local, em Windows e macOS, e registrar a diferença vs alpha.2.
- Validar com tarefas reais do projeto, não só o corpus de fatos.

## 8. Reprodução
```
R=research/intelligentia-001; SRC=<raiz src/ da alpha.2 @ 89f3b4f>
python3 -I $R/experiments/e0_eff002_reanalysis.py <results da efficiency-002 @ 5a2cbc3> $R/data/e0_eff002_reanalysis.json
python3 -I $R/experiments/e1_tokens.py      $SRC $R/data/e1_tokens.json 10
python3 -I $R/experiments/e2_memory.py      $SRC $R/data/e2_memory.json 8
python3 -I $R/experiments/e2b_governance.py $SRC $R/data/e2b_governance.json
python3 -I $R/experiments/e3_adaptive.py    $R/data/e3_adaptive.json 40
python3 -I $R/experiments/e4_integration.py $SRC $R/data/e4_integration.json 10
python3 -m unittest discover -s $R/tests -v
```
Somente biblioteca padrão do Python. Os hashes dos dados estão em `MANIFEST.json`.
