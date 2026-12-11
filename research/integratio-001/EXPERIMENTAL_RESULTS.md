# Resultados · CP-001

## Referências recuperadas

- Atual da branch de produto: 7e21606601d5558ee1e8a298ad1fa03090a07475, versão 0.7.0a1 e árvore f148533744c4b6ff31ce5c99e9f24f7d193ce276. Commit e árvore comparados com GitHub; git fsck concluiu. [Core Evolution e checkpoints](https://github.com/MaxxArtes/ai-coordinator/tree/7e21606601d5558ee1e8a298ad1fa03090a07475/docs/core-evolution-001)
- CONTINUUM em ed73a51921c055991f2c477faf58fa0f83fcdf88, CP-006. [Relatório](https://github.com/MaxxArtes/ai-coordinator/blob/ed73a51921c055991f2c477faf58fa0f83fcdf88/research/continuum-001/checkpoints/CP-006.md)
- Quick 001 recuperado de relatório e CSV, com campanha e metadados do JSON. 9/9 tarefas aprovadas, uma repetição, 0/6 chamadas CLI nos braços B/C. Os artefatos de origem não são republicados aqui; esses números não demonstram efeito do Core.
- Controle do estudo atual: tag v0.6.1 em 678e0f6dd8f1e8c2aaf3a88210a1f1a02f318f73. O Quick 001 usou pacote instalado identificado pelo manifesto, sem atribuir a ele o commit da tag.

## Gate

| Teste | Resultado neste laboratório |
|---|---|
| T01 Sessão | Inicializou Store, identidade e capacidades da fixture |
| T02 Leitura | Conteúdo idêntico e recibo persistido |
| T03 Linhas | Recorte autorizado e recibo |
| T04 AST | Declaração presente, corpo ausente, recibo |
| T05 Terminal | Comando fixo via ToolBroker, exit code 7 preservado |
| T06 Compressão | Código, stderr, resumo e logs íntegros na fixture |
| T07 MCP | Cliente real stdio, schema, chamada, rejeição de entrada inválida e recibo SQLite ligado ao JSONL |
| T08 Lote | Duas etapas, dois recibos |
| T09 Negação | Escopo e caminho fora da fixture recusados |
| T10 Falha | Oracle indeterminado, falha fechada sem despacho |
| T11 Cancelamento | Filho conhecido encerrou e nova sessão leu; cancelamento MCP em voo e descendentes pendentes |
| T12 Caminho alternativo | Rejeição pelo driver sintético; gate nativo não liberado |

15 testes experimentais aprovados. Na suíte dirigida do produto foram 32 aprovações e 1 falha na alpha; na tag estável, 25 aprovações e 1 falha. A falha comum foi o teste de stdin de worker com sandbox obrigatório. O diagnóstico do lançamento na alpha foi Landlock indisponível, com aborto fail-closed. bwrap com namespaces também foi recusado pelo host. Esses resultados preservam o bloqueio do gate nativo. As primeiras iterações corrigiram o caminho do arquivo SQLite no teste MCP e o formato de linhas no leitor do benchmark; os resultados aqui vêm da rodada posterior.

## Quick 002 determinístico

| Braço | Corretas | Recibos | Linhas | Bytes medianos | Mediana | P95 |
|---|---:|---:|---:|---:|---:|---:|
| A Nativo | 24 | — | 960 | 37.442 | 0,039 ms | 0,157 ms |
| B 0.6.1 | 24 | 24 | 960 | 37.589 | 0,349 ms | 0,475 ms |
| C 0.7.0a1 | 24 | 24 | 9 | 522 | 0,329 ms | 0,602 ms |
| D 0.7.0a1 com MCP experimental | 24 | 24 | 9 | 569 | 1,678 ms | 2,115 ms |

Sessão MCP, incluindo descoberta, 599 ms nesta rodada. D reduziu o payload reserializado em 98,5% frente à leitura integral B e acrescentou aproximadamente 1,35 ms por chamada em relação à mediana de C. Em um controle alternativo de 60 pares, o recorte nativo produziu 361 bytes, demonstrando que o ganho de volume decorre do recorte. O diferencial demonstrado do Broker foi a trilha verificável de autorização e conclusão. Total de 72 recibos verificados nos braços mediados. Tokens, CPU da árvore, RSS, custo e segurança do agente permanecem desconhecidos.

Smoke CLI para pytest, pip, npm, Git e Bash. Cargo e PowerShell indisponíveis no ambiente. A fixture repetitiva passou de 911 bytes/101 linhas para 47 bytes/2 linhas no preview, com logs originais recuperados. Nas saídas pequenas de ferramentas reais a redução foi apenas a quebra final de linha; não há evidência de compressão material nessas amostras. A política candidata conserva todo stderr e o stdout de falhas; para sucessos, omite apenas progresso que corresponde ao padrão sintético.

## PMGLT e decisão

- **Problema:** instalação e preâmbulo não asseguram participação. **Mecanismo:** adapter chama Broker real via MCP tipado. **Garantia:** conteúdo correto e autorização/conclusão pareadas para a fixture. **Limites:** gestão por agente e perímetro real ainda pendentes. **Transferência:** pilotar Codex e depois OpenCode com a mesma evidência.
- **Problema:** saída extensa domina o contexto. **Mecanismo:** leitura limitada na fonte e logs de progresso com recuperação. **Garantia:** recorte exato e log íntegro no cenário. **Limites:** tokens e ganho em saídas reais extensas ainda não medidos. **Transferência:** wrappers fixos e tool schemas comuns.
- **Problema:** estado desconhecido do backend. **Mecanismo:** preflight fail-closed. **Garantia:** operação recusada nos ensaios. **Limites:** cenário sem Landlock, sem Windows. **Transferência:** usar os mesmos estados na homologação local.

[Dados Quick 002](experiments/results/quick002.json) · [HTML](experiments/results/quick002.html) · [Gate](experiments/results/gate.log) · [Verificação](experiments/results/verification.json)

## Agrupamento de leituras · CP-002

Doze pares de seis leituras. Uma chamada em lote levou **5,02 ms de mediana** frente a **13,15 ms** em seis chamadas individuais. Redução de 61,8% na razão das medianas; diferença pareada mediana de −8,56 ms. Os 144 passos tiveram recibos individuais de autorização e conclusão. O payload reserializado caiu aproximadamente 7,2%. A amostra é local, com passos pequenos e serializados. [Protocolo e dados](checkpoints/CP-002.md)
