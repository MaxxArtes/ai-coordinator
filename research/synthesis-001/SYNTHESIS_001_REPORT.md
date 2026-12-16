# SYNTHESIS 001: consolidação das pesquisas e plano para alpha.3/Windows

Missão DUET-009 · claude-duet · branch `research/cloud/synthesis-001` (base alpha.2 `feature/core-evolution-001` @ 89f3b4f) · 16/12/2026.

Esta missão só consolida. Não roda experimento novo, não altera dashboard, `main`, `src/`, runtime, MCP nem o percentual oficial (73%). Não declara concluída nenhuma missão que não foi executada.

## Resultado em uma frase

As pesquisas provaram no Linux da nuvem o núcleo de distribuição seguro (reivindicação atômica, lease, fencing, idempotência) e quatro correções de segurança, mas nada foi validado na alpha.3, no Windows ou no macOS, e a integração com agentes reais está limitada ao Claude Code 2.1.322 com revisão humana. O próximo passo que destrava quase tudo é ter a alpha.3 e uma bancada Windows para homologação.

## 1. Inventário de evidência

32 afirmações, cada uma com branch e commit conferidos (`data/evidence_ledger.csv`, checado por `scripts/check_ledger.py`: todos os commits estão nas branches citadas).

| Tipo | Quantas | O que significa |
|---|---|---|
| Físico | 13 | Medido de verdade, no Linux da nuvem (ou GitHub), sem agentes reais |
| Físico com agente real | 1 | EFFICIENCY 002: 52 execuções reais do Claude Code |
| Simulação | 9 | Relógio virtual, falhas sorteadas, adaptadores falsos |
| Documental | 4 | Leitura de código ou documentos, sem execução |
| Homologação pendente | 5 | Plano existe, nada executado (Windows, alpha.3, tokens reais) |

### Missões da fila do Duet

| Missão | Comprovado | Tipo | Negativo ou lacuna |
|---|---|---|---|
| DUET-001 DISTRIBUTIO 001 | Atômica + lease + fencing + idempotência: 0 duplicatas com 8 processos (controle 1.397–1.533); git push com 1 vencedor em 5/5 | físico | Issues sem escrita condicionada; 287 tarefas não terminam |
| DUET-002 DISTRIBUTIO 002 | Protótipo integrado sem violação com crash real, kill -9 e partição | físico | Nenhuma ordenação reduziu espera máxima sem perder prazo (simulação) |
| DUET-003 SESSIONIS 001 | Sessão opaca com prova de posse fecha o corpus de ataques; ocioso 120 min, absoluto 12 h | simulação | Código MCP RC4/TOTP ausente do repositório |
| DUET-004 AUCTORITAS 001 | Modelo de autoridade 45/45, 0 violações em 20.000 | simulação | `open_session` não confere o emissor no servidor (código alpha.2) |
| DUET-005 NATIVITAS 001 | Hook de 26–30 ms para 1,7–1,8 ms com serviço + cliente C | físico (Linux) | Cache Git por HEAD/index errado (51/900); Windows só planejado |
| DUET-006 INTELLIGENTIA 004 | 39–60% menos bytes de contexto, 0 respostas erradas | simulação | Tokens só estimados |
| DUET-007 GOVERNANTIA 002 | 27–66% menos prazos perdidos, 0 estouros de orçamento | simulação | Envelhecimento para grandes e ritmo de gasto pioram; CPU suposta |
| DUET-008 COMPATIBILITAS 001 | Contrato fail-closed sem violações em 10.000 tarefas | simulação | Sem evidência de cancel/streaming/resultado/estado em nenhum agente |

### Pesquisas anteriores (não refeitas aqui)

- **CORRECTIO 001:** NEW-01 (replay no ledger), DEF-16/17 (conexão SQLite) e corrida do MCP comprovados no Linux com patch. p99 < 250 ms não atingido. NEW-04, NEW-05 e integrações dependem da alpha.3.
- **INTELLIGENTIA 001–003:** memória verificada com migração e rollback comprovada na candidata pós-CORRECTIO (0 regressões). Mapa completo de símbolos sempre carregado piora tarefas pequenas.
- **MODULARITAS 001:** patch mínimo com a suíte completa (1.333 testes) igual; instalação offline com hashes em 3.11, 3.13 e 3.14. Windows e macOS só com wheels conferidos.
- **EFFICIENCY 002:** única medição com agente real; o ciclo de rejeição de ferramentas custa +59%/+105% de tokens e some com `alwaysLoad`.
- **INTEGRATIO 001 e EXPLORATIO 001:** ponte MCP → ToolBroker mais rápida e com recibos; a alpha.2 reconcilia perda de ACK.
- **CONTINUUM 001:** plano de homologação Windows (shells, contenção de processos, ACEs) escrito, não executado.
- **GOVERNANTIA-VALIDATIO 001:** ordenação por previsão perde para FIFO quando a previsão é ruim.

## 2. O que falta para valer na alpha.3 e no Windows

Nada desta lista foi feito. São dependências, em ordem.

| # | Item | Depende de | Origem |
|---|---|---|---|
| D1 | alpha.3 acessível (no remoto ou numa bancada local do Maxx) | Maxx | todas |
| D2 | Definições originais da VERITAS (NEW-xx, DEF-xx) | Maxx | CORRECTIO |
| D3 | Código e documentação do MCP RC4 (sessão, TOTP) | Maxx | SESSIONIS, AUCTORITAS |
| D4 | Bancada Windows descartável com sandbox | Maxx | CONTINUUM, NATIVITAS, GOVERNANTIA |
| D5 | Homologação real de capacidades dos agentes | D1, D4 | COMPATIBILITAS |

## 3. Prioridades de integração

Critério: primeiro o que corrige falha de segurança comprovada, depois o que é base para o resto, por fim o que só melhora desempenho. Detalhes em `INTEGRATION_PLAN.md`.

1. **P1 Correções de segurança comprovadas** (CORRECTIO NEW-01, DEF-16/17, corrida do MCP; AUCTORITAS emissor em `open_session`). Depende de D1 e D3.
2. **P2 Núcleo de distribuição** (reivindicação atômica, lease, fencing, idempotência, outbox). Depende de D1.
3. **P3 Contrato de compatibilidade fail-closed** (matriz como dado, capacidade declarada ignorada, validação por mensagem). Depende de D1.
4. **P4 Windows nativo** (serviço de hook com named pipe e ACL, contenção de processos, medição de CPU). Depende de D4.
5. **P5 Sessão O5** (prova de posse, 120 min/12 h). Depende de D3.
6. **P6 Memória verificada e contexto sob orçamento.** Depende de D1 e de medição de tokens reais.
7. **P7 Agendamento** (EDF 0,5 + trava de CPU + calibração), primeiro em modo sombra. Depende de P4 para medir CPU.

## 4. Auditoria independente

Plano em `AUDIT_PLAN.md`: reprodução por quem não escreveu o código, a partir de checkout limpo, com as sementes fixas; ablações e controles negativos repetidos; verificação de que nenhuma branch de pesquisa tocou `main`, `src/` operacional, MCP ou o percentual oficial.

## Comprovado, parcial, negativo

- **Comprovado:** inventário de 32 afirmações com commits conferidos; 3 testes do inventário OK.
- **Parcial:** a classificação de afirmações das pesquisas anteriores vem dos relatórios delas, não de nova execução.
- **Negativo:** nada pronto para declarar homologado em alpha.3, Windows ou macOS.

## Limitações

- Sem execução nova; os números citados são dos relatórios de origem.
- A alpha.3 continua fora do remoto; VERITAS, REALIS e o MCP RC4 continuam ausentes.
- O dashboard e o percentual oficial (73%) não foram tocados nem reavaliados.
- Horários registrados na fila para DUET-003 a DUET-008 foram corrigidos pelos commits (ver Registro); nenhuma missão usou os 60 minutos.
