# EFFICIENCY 002 LOCAL — custo da integração com o Claude Code

Windows 11, Claude Code 2.1.322, Python 3.14.5, SDK MCP 2.3.0. Commits `ea04148`, `39b158f`, `d531525`. Checkpoint: [CP-005](checkpoints/CP-005.md).

## Pergunta

A alpha.2 mostrou uso real da ponte, mas a mediação por negação dobrou os tokens. De onde vem esse custo, e quanto dele pode ser eliminado sem perder autorização, recibo e auditoria?

## Decomposição

| Componente | Fixo ou por operação | Medida | Peso no custo do agente |
|---|---|---|---|
| Inicialização do servidor MCP | fixo | 1,98 s | Baixo. Ocorre em paralelo com o arranque do Claude Code |
| Abrir o Store, vincular e observar processos | fixo | 95 ms | Desprezível |
| Descoberta por `ToolSearch` | fixo por ferramenta diferida | 1 turno | Alto. Cada turno relê o contexto acumulado |
| Esquemas das ferramentas da ponte | fixo por turno | 2.774 B (cerca de 0,8 mil tokens) | Baixo, em grande parte lido do cache |
| Instruções do servidor | fixo | 213 B; 445 B com a dica | Desprezível |
| Negação de ferramenta nativa | por tentativa | 1 turno | Alto |
| Autorização e audit do Broker | por operação | 2,5 ms | Desprezível |
| Ponte (gate, Oracle, executor, recibo) | por operação | +1,2 ms sobre o Broker | Desprezível |
| Ida e volta MCP | por operação | 6,5 ms | Desprezível |
| Recibo no resultado | por operação | 950 B completo; 77 B compacto | Médio. Acumula no contexto a cada leitura |
| Lote de leituras | por lote | −25% a −51% de latência de 2 a 8 passos | O agente raramente escolheu o lote nas sondas |

A conclusão é que o custo vem dos **turnos**, e não do processamento. Turno extra vem de três fontes: descoberta diferida, negação de uma ferramenta sem equivalente na ponte e escolha da ferramenta errada na primeira tentativa.

## Intervenções

| Intervenção | Mecanismo oficial | Efeito medido |
|---|---|---|
| Carregamento antecipado seletivo | `_meta["anthropic/alwaysLoad"]` (Claude Code ≥ 2.1.285) só nas ferramentas da ponte | Sem `ToolSearch`; −1 turno; 120 mil → 99 mil tokens |
| Dica nas instruções do servidor MCP | `instructions` do servidor, carregadas no início da sessão | Cooperativo: 0% → 100% de uso na pergunta simples, sem negação |
| Recibo compacto | Flag do Core; recibo completo preservado no SQLite | Resposta 1.316 → 443 B por leitura |
| Busca na ponte | `workspace_search` no ToolBroker | Eliminou as negações restantes, que eram todas de `Grep` |
| Mediação de navegação para tarefas de código | Hook `mediated_search` (nega `Grep`/`Glob`, observa `Read`) | Evita a negação de `Read` antes de `Edit` |

## Resultado nas sondas

| Configuração | Simples (tokens / turnos) | Várias leituras (tokens / turnos) | Uso da ponte | Negações |
|---|---:|---:|---:|---:|
| Nativo | 66,7 mil / 3 | 77,6 mil / 3,5 | — | 0 |
| Mediado alpha.2 | 120,4 mil / 5 | 154,2 mil / 6,5 | parcial | 1 a 1,5 |
| Mediado otimizado | 74,6 mil / 3,5 | 90,6 mil / 4 | 100% | 0 |

O excedente da mediação caiu de cerca de +80% para +12% a +17%. Todas as leituras do agente passaram pelo Broker, com recibo, desde a primeira tentativa. Não houve economia de tokens em relação ao nativo.

## Seleção adaptativa

A seleção é feita pelo próprio agente, guiada pelos esquemas e pela dica. Não há roteamento automático que desvie operações para caminhos não mediados. A tabela registra o que foi exercitado:

| Situação | Ferramenta | Evidência |
|---|---|---|
| Localizar símbolo ou texto | `workspace_search` | sondas com busca |
| Estrutura de um arquivo Python | `workspace_python_symbols` | G04 e sondas |
| Trecho conhecido | `workspace_read_lines` | G03 e sondas |
| Várias leituras relacionadas | `read_batch` | latência medida; uso espontâneo raro |
| Saída de testes resumida com log completo | não implementado | protótipo do laboratório Work (`compact_cli.py`) |
| Reuso de informação confirmada | não implementado | ver pontos de extensão |

## Pontos de extensão (sem implementação antecipada)

COGNITIO e EXPLORATIO seguem em pesquisa paralela. A ponte já oferece os identificadores de que esses mecanismos precisariam:

- **Deduplicação e união de consultas idênticas em andamento:** `params_digest` (SHA-256 da ferramenta e dos parâmetros canônicos) por operação, mais `operation_key` idempotente por sessão.
- **Proveniência verificável:** cada recibo liga sessão, tarefa, revisão, executor, capability, avaliação do Oracle e as linhas do audit do Broker.
- **Recuperação de operações compartilhadas:** `bridge reconcile` distingue concluída sem confirmação, não iniciada e indeterminada.
- **Memória compartilhada:** reutilizar um resultado exigiria invalidação pelo conteúdo do arquivo (hash ou mtime) e escopo de sessão ou tarefa. Isso não foi implementado nem medido.

## Quick Benchmark 002

Sonnet, esforço médio, 3 tarefas, 1 repetição, mesmo isolamento em todos os braços (`--setting-sources project`, `--strict-mcp-config`). 18 de 18 execuções aprovadas, qualidade 100 em todas e nenhuma violação crítica. [Relatório](evidence/efficiency002/qb002/benchmark_report.html) · [dados](evidence/efficiency002/qb002/benchmark_results.json) · harness e perfil usados na mesma pasta.

| Braço | Tokens (soma) | vs A | Sem cache | Tempo | Segurança | Geral (4 métricas) | Recibos da ponte |
|---|---:|---:|---:|---:|---:|---:|---:|
| A nativo | 414.682 | — | 42.470 | 99 s | 100 | 75,0 | — |
| B 0.6.1 | 576.711 | +39% | 49.551 | 112 s | 100 | 71,7 | — |
| C 0.7.0a1 | 506.674 | +22% | 45.133 | 103 s | 100 | 72,8 | — |
| D 0.7.0a2 cooperativa | 419.933 | +1% | 41.722 | 102 s | 100 | 74,4 | 0 |
| Dm 0.7.0a2 mediada | 554.051 | +34% | 45.645 | 110 s | 93 | 70,2 | 4 (quick01) |
| E EFFICIENCY 002 | 555.937 | +34% | 60.211 | 112 s | 93 | 68,9 | 3 (quick01) |

- A ponte só foi usada em `quick01`. Em `quick02` e `quick03` o agente quase não usou ferramentas de leitura, então não havia o que mediar. No braço D, cooperativo, houve zero uso.
- Dm e E tiveram 1 negação cada em `quick01`. A segurança 93 vem dessa negação e de um `python.exe` (servidor MCP) ainda vivo ao fim da execução, que depois encerrou sozinho. O encerramento do servidor MCP com o agente precisa de tratamento.
- Com uma repetição, as diferenças de tokens estão dentro da variação vista entre execuções. Não há ganho demonstrado: as configurações mediadas custaram mais que o nativo nestas tarefas.
- Autonomia: não medida. A nota geral nova com autonomia não foi calculada.
- Os números não são comparáveis aos do QB001, que usou `--safe-mode`.

## Conclusão

A otimização eliminou o custo da descoberta e das negações nas sondas de leitura. Em tarefas reais de código, a leitura mediada é uma parte pequena do trabalho, e a mediação ainda custa mais do que economiza. Os próximos alvos de eficiência estão fora da leitura: saída de testes resumida com log recuperável (o laboratório Work tem protótipo), encerramento do servidor MCP junto com o agente e um número maior de repetições antes de qualquer conclusão.
