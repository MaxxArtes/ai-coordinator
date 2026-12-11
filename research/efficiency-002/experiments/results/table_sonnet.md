| Modelo | Braço | n | Acerto | Turnos | Tokens totais | Δ vs A | Sem cache | Cache leitura | Cache criação | Saída | Tempo ms | Δ tempo | Chamadas | ToolSearch | Erros/negações | Recibos pareados |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sonnet | A native | 2 | 1.00 | 2.0 | 14363 | +0% | 2036 | 12327 | 1750 | 282 | 2480 | +0% | 1.0 | 0 | 0 | 0 |
| sonnet | E native tools, transparent hook mediation via ToolBroker | 2 | 1.00 | 2.5 | 18134 | +26% | 1390 | 16744 | 1062 | 322 | 3116 | +26% | 1.5 | 0 | 0 | 3 |
| sonnet | H hook denies native + MCP deferred + ToolSearch (local 'mediated') | 2 | 1.00 | 3.5 | 29421 | +105% | 5880 | 23540 | 5560 | 311 | 3400 | +37% | 2.5 | 2 | 0 | 3 |
| sonnet | I hook denies native + MCP alwaysLoad + ToolSearch | 2 | 1.00 | 2.0 | 15276 | +6% | 4540 | 10736 | 4314 | 222 | 2591 | +4% | 1.0 | 0 | 0 | 2 |
