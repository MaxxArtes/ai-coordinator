| Modelo | Braço | n | Acerto | Turnos | Tokens totais | Δ vs A | Sem cache | Cache leitura | Cache criação | Saída | Tempo ms | Δ tempo | Chamadas | ToolSearch | Erros/negações | Recibos pareados |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| haiku | A native | 3 | 1.00 | 3 | 24507 | +0% | 1715 | 22792 | 1224 | 485 | 3219 | +0% | 2 | 0 | 0 | 0 |
| haiku | B cooperative MCP (deferred) + instructions | 3 | 1.00 | 4 | 27466 | +12% | 3172 | 24466 | 2599 | 574 | 4183 | +30% | 3 | 0 | 0 | 9 |
| haiku | C hook denies native file tools, MCP deferred | 3 | 1.00 | 3 | 27191 | +11% | 2727 | 24468 | 2121 | 594 | 3694 | +15% | 2 | 0 | 0 | 8 |
| haiku | D MCP alwaysLoad, native file tools absent | 3 | 1.00 | 3 | 17071 | -30% | 3600 | 13447 | 2974 | 620 | 3892 | +21% | 2 | 0 | 0 | 8 |
| haiku | E native tools, transparent hook mediation via ToolBroker | 3 | 1.00 | 4 | 25023 | +2% | 2231 | 22792 | 1558 | 649 | 4081 | +27% | 3 | 0 | 0 | 8 |
| haiku | F hook denies native file tools, MCP alwaysLoad | 3 | 1.00 | 3 | 27089 | +11% | 2623 | 24468 | 2115 | 507 | 3435 | +7% | 2 | 0 | 0 | 8 |
| haiku | G cooperative MCP deferred + ToolSearch available | 3 | 1.00 | 4 | 30506 | +24% | 4929 | 25552 | 4162 | 761 | 4469 | +39% | 3 | 3 | 0 | 7 |
| haiku | H hook denies native + MCP deferred + ToolSearch (local 'mediated') | 3 | 1.00 | 5 | 39048 | +59% | 3907 | 35107 | 3084 | 792 | 5453 | +69% | 4 | 3 | 3 | 6 |
| haiku | I hook denies native + MCP alwaysLoad + ToolSearch | 3 | 1.00 | 4 | 27170 | +11% | 2981 | 24189 | 2447 | 528 | 3602 | +12% | 3 | 0 | 0 | 9 |
| haiku | J native default tools + ToolSearch, no MCP | 3 | 1.00 | 3 | 24238 | -1% | 1725 | 22513 | 1229 | 490 | 3362 | +4% | 2 | 0 | 0 | 0 |
