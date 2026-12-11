# Evidências e cobertura

| Frente | Evidência disponível | Pendente |
|---|---|---|
| EXP-001/002 | Objetivo abstrato com estratégias determinísticas de varredura e índice | Planejamento livre por LLM |
| EXP-003 | Construção e reuso de índice auxiliar pelo simulador | Criação, auditoria e isolamento de ferramentas novas |
| EXP-004 | Fallback por indisponibilidade simulada do índice | Interrupção e cancelamento real |
| EXP-005/006 | Escolha de slot por relógio virtual; controle de operações em voo | Especialização, redistribuição em produção e independência de processos |
| EXP-007 | Custos e dependência de modelo de carga expostos | Critério de parada por ganho marginal |
| COG-001 | Matriz de quatro controles de memória | Dados reais e custo físico |
| COG-002 | Dois grafos lógicos com arestas entre recibos e afirmações | Projeção persistente de arquivos, símbolos e dependências |
| COG-003/004/005 | Reuso dentro da execução, troca de versão e contradições | Transferência entre sessões independentes |
| COG-006 | Protocolo de promoção de estratégias e ensaio holdout | Registro durável e reteste entre missões |

Resultados negativos e medidas no [benchmark](BENCHMARK_RESULTS.md). Os invariantes exercitados estão no [relatório de segurança](SECURITY_REPORT.md).

## Segunda etapa

[CP-002](checkpoints/CP-002.md) mede recuperação, reuso entre processos com recibos reais e verificação adaptativa. O digest completo da resposta precisa ter uma fonte autorizada, pois a auditoria atual limita o resumo do resultado.

[CP-003](checkpoints/CP-003.md) acrescenta autonomia determinística com tempo/CPU/RSS observados, escalabilidade de partição, antecipação em dois conjuntos de sementes, encerramento de subprocessos da fixture e prova experimental de digest completo.

[CP-004](checkpoints/CP-004.md) valida a separação entre cancelar uma inscrição e cancelar o trabalho compartilhado em threads de fixture. Sob perda do executor, o protótipo prefere informar falha aos consumidores em vez de reexecutar autonomamente.

[CP-005](checkpoints/CP-005.md) exercita publicação de evidência e conhecimento sob saída abrupta. Uma transação observável evitou publicações parciais, e o histórico da prova evitou reenvio após commit sem ACK.

[CP-006](checkpoints/CP-006.md) retesta em checkout separado da alpha.2. Reconciliação do BridgeRuntime real já evita reexecução, porém o recibo atual comprova a conclusão, não a recuperação do conteúdo para outro consumidor.
