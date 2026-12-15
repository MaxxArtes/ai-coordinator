# CORRECTIO RESEARCH 001 · relatório final

Ramo `research/cloud/correctio-001`, base alpha.2 `89f3b4f` (0.7.0a2). Linux x86_64, Python 3.13.18.
A alpha.3 não está no remoto e as definições originais da VERITAS (NEW-xx, DEF-xx) não estão em nenhum ramo ou tag.
Cada achado foi identificado pela descrição da campanha mais leitura do código; a correspondência precisa ser conferida contra o relatório da VERITAS.
`src/` não foi alterado. Correções estão em `patches/`, aplicadas só em cópias temporárias. Nenhum percentual oficial foi alterado, nenhuma API paga usada, só credenciais sintéticas.

## Resultado por item

| Item | Classificação | Evidência |
|---|---|---|
| NEW-01 replay no ledger | Comprovada experimentalmente | CP-001; 8/9 variantes aceitas na alpha.2, 0 com patch |
| NEW-02 ReDoS no ToolBroker | Comprovada experimentalmente; depende de aprovar `regex` | CP-001; processo parado 1,09 s → prazo de 1 s com lacuna de 5 ms |
| NEW-03 checkpoint gravado e relatado como falha | Comprovada (Linux); Windows dependente de homologação | CP-002 |
| NEW-04 TelemetryBatcher | Regras comprovadas no protótipo; correção real dependente da alpha.3 | CP-003 |
| NEW-05 equivalência da busca | Pré-filtro seguro comprovado (0/50 diferenças); busca da alpha.3 dependente da alpha.3 | CP-003 |
| DEF-03 descendentes | Espera de grupo comprovada (2,0 s → 0,002 s); contenção de escapados parcialmente comprovada | CP-002 |
| DEF-06 revisão obsoleta | Promissora (decisão de produto) | CP-002 |
| DEF-08 homologação Linux | Parcialmente comprovada (suíte Linux), critérios não encontrados | CP-002 |
| DEF-14 concorrência na ponte | Invariantes comprovadas; queda entre cobrança e registro promissora | CP-002 |
| DEF-16/17 conexão SQLite compartilhada | Comprovada experimentalmente (Linux): queda do interpretador 6/6 → 0 | CP-002 |
| DEF-19, DEF-26 | Bloqueados (sem definição) | CP-002 |
| Corrida na inicialização do MCP (achado novo) | Comprovada experimentalmente | CP-004 |
| Integrações (OperationResultStore etc.) | Bloqueada / dependente da alpha.3 | CP-003 |
| p99 < 250 ms | Não atingido sob concorrência; limite estrutural, não dos patches | CP-004 |
| Startup ≤ 500 ms | Comprovado (frio 248–285 ms) | CP-004 |
| Isolamento de credenciais no Windows | Dependente de homologação operacional | CP-004 |
| Portão de identidade de runtime | Promissora | CP-004 |
| Época de schema | Bloqueada (banco sem campo de versão) | CP-004 |

Rejeitadas: `google-re2` como motor único (recusa backreference e lookaround, diverge em `İ`); processo filho por busca (~150 ms fixos);
`lower()`/`casefold()`/divisão por `\n` na busca otimizada (6, 6 e 11 diferenças); lote de telemetria para registros críticos.

Todos os 5 patches estruturais juntos: 1287 testes passam (1273 do produto + 14 da pesquisa), as mesmas 2 falhas de ambiente da base.

Relatórios por área: SECURITY_, STRUCTURAL_, STABILITY_, EFFICIENCY_, MCP_, OPERATIONAL_IDENTITY_. Planos: CROSS_PLATFORM_VALIDATION_PLAN, CORRECTIO_IMPLEMENTATION_PLAN, NEXT_IMPLEMENTATION_INSTRUCTIONS. Registros: MUTATION_TEST_REGISTER, HOMOLOGATION_MATRIX. Checkpoints em `checkpoints/CP-001..CP-004.md`, dados brutos em `raw/`.
