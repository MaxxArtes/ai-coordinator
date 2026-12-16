# COMPATIBILITAS 001: matriz de compatibilidade e contratos de adaptador

Missão DUET-008 · claude-duet · branch `research/cloud/compatibilitas-001` (base alpha.2 `feature/core-evolution-001` @ 89f3b4f) · 16/12/2026.

## Resultado em uma frase

Pela evidência que existe no repositório, só o Claude Code 2.1.322 pode receber tarefas, e mesmo ele não pode fechar nenhuma tarefa sozinho: cancelamento, streaming, resultado estruturado e consulta de estado não têm evidência em nenhum dos quatro agentes, então tudo termina em revisão humana. O contrato fail-closed proposto teve 0 violações em 10.000 tarefas simuladas com falhas injetadas; o controle que confia no que o adaptador declara teve 12.507 usos de capacidade não verificada, 799 efeitos duplicados e 382 efeitos depois do cancelamento.

## Natureza da evidência

| O quê | Tipo |
|---|---|
| Níveis da matriz | Transcritos de documentos da alpha.2 (INTEGRATION_MATRIX.md, CLAUDE_CODE_ADAPTER.md, KNOWN_LIMITATIONS.md, docs/desktop/provider-telemetry-matrix.md). Não remedidos aqui. |
| Contrato, coordenador, oráculo | Protótipo em Python, só simulação. |
| Fuzz E1 e ablação E2 | Simulação com adaptadores falsos e falhas sorteadas. Nenhum agente real foi chamado. |
| alpha.3, Windows, macOS | Nada validado. A alpha.3 não está no remoto. |

## 1. Matriz

Ver `COMPATIBILITY_MATRIX.md` (gerada do código por `scripts/render_matrix.py`). Resumo:

- **Claude Code 2.1.322:** MCP stdio, ponte CLI, observação do executor, mediação de leitura via PreToolUse e hook com `onFailure: block` confirmados. Telemetria de tokens e cota só em testes unitários. Sem sandbox do sistema operacional no Windows nativo.
- **Codex 0.175.0 e OpenCode 2.5.1:** MCP apenas documentado (pendente de homologação). Telemetria unitária.
- **AGY 1.5.16:** só telemetria de cota, unitária. Nenhum transporte com evidência.
- **Os quatro:** nenhuma evidência para cancelamento nativo, streaming, resultado estruturado ou consulta de estado.

## 2. Contrato

Níveis: 0 desconhecido, 1 documental, 2 unitário, 3 confirmado. Uso real exige 3.

1. **Capacidade efetiva** = nível da matriz para (agente, capacidade), rebaixado a 0 se a versão não analisa, não está entre as versões testadas, o agente é desconhecido ou a capacidade está em quarentena. `2.1.399` e `2.x` caem para 0; `v2.1.322` é aceita.
2. **O que o adaptador declara não conta.** A declaração é registrada como pista, nunca como permissão.
3. **Plano fail-closed por operação** (REQUIRES no protótipo):
   - despacho exige `mcp_stdio`; sem ele, recusa.
   - leitura sensível exige mediação de leitura, hook fail-closed e observação do executor; sem eles, recusa a leitura.
   - cancelamento sem `cancel` confirmado: fencing (novo token), encerrar o processo e reconciliar.
   - saída sem `streaming`: só o resultado final.
   - resultado sem `structured_result`: revisão humana.
   - reconciliação sem `state_query`: estado incerto vai para revisão humana.
4. **Por mensagem, mesmo com capacidade confirmada:** token de fencing atual, deduplicação por (seq, tipo), sequência contígua e validação do resultado contra a tarefa. Lacuna ou resultado ausente vira `uncertain_review`.
5. **Estados finais:** `refused`, `done`, `result_review`, `uncertain_review`, `cancelled_review`, `cancelled_reconcile`. Só `done` libera sem humano.

## 3. Experimentos

### E1: fuzz (5 sementes × 2.000 tarefas por modo)

Perfis: Claude Code em 2.1.322, 2.1.399, v2.1.322 e 2.x; Codex; OpenCode; AGY; agente desconhecido. Adaptadores declaram capacidades aleatórias. Falhas: perda 5%, duplicação 15%, reordenação 10%, queda 5%, cancelamento ignorado 30%, resultado corrompido 5%. Cancelamento em 30% das tarefas.

| Modo | Violações | Estados |
|---|---|---|
| fail_closed (evidência atual) | 0 | refused 7.516 · result_review 1.199 · cancelled_review 756 · uncertain_review 529 · done 0 |
| homologated_projection (HIPOTÉTICO: cancel, structured_result e state_query confirmados no Claude Code) | 0 | done 1.150 · result_review 49 · cancelled_reconcile 756 |
| homologated_no_validation (mesma hipótese, sem validar cada resultado) | 49 resultados corrompidos aceitos | |
| trusting (confia no declarado, sem fencing nem sequência) | 382 efeitos após cancelamento · 799 efeitos duplicados · 143 resultados corrompidos aceitos · 476 `done` com lacuna · 12.507 usos de capacidade não verificada | done 2.801 · cancelled 1.932 |

### E2: ablação (mesmo fuzz, matriz hipotética, tirando uma salvaguarda por vez)

| Braço | Violação que aparece |
|---|---|
| completo | nenhuma |
| sem fencing | 123 efeitos após cancelamento |
| sem deduplicação | 265 efeitos duplicados |
| sem checagem de sequência | 279 `done` com lacuna ou incompleto |
| sem validação do resultado | 49 resultados corrompidos aceitos |

Cada salvaguarda cobre exatamente uma classe de falha e nenhuma é redundante. O oráculo detecta as quatro classes, o que mostra que ele tem poder de detecção (não é um 0 trivial).

## Comprovado, parcial, negativo

- **Comprovado (simulação):** o contrato fail-closed não aceita versão não testada, ignora capacidade declarada, bloqueia efeito depois do cancelamento, deduplica e não fecha tarefa corrompida ou incompleta. 8 testes OK.
- **Parcial:** a matriz é transcrição de documentos, não medição; a projeção homologada é hipotética.
- **Negativo:** hoje nenhuma tarefa fecha sem humano, e Codex, OpenCode e AGY não podem receber tarefas. Uma capacidade confirmada não dispensa a validação de cada mensagem (49 corrompidos passariam).

## Limitações

- Nenhum agente real foi chamado; nenhum suporte foi presumido além do documentado.
- O modelo de falhas é sorteado e simplificado (sem tempo real, sem processos filhos, sem rede).
- A validação do resultado no protótipo é uma igualdade de texto; na prática exige esquema e checagem do efeito.
- Versões testadas são as citadas nos documentos da alpha.2; a alpha.3 e outras versões ficam em 0 até homologação.
- Nada validado em Windows ou macOS.

## Reprodução

```
python3 -I scripts/e1_fuzz.py data
python3 -I scripts/e2_ablation.py data
python3 -I scripts/render_matrix.py
python3 -I tests/test_compatibilitas_001.py -v
```
