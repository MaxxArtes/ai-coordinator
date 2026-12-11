# Análise de descoberta de ferramentas

## Como o Claude Code 2.1.345 decide o que entra no prompt

| Condição | Ferramentas MCP no prompt inicial | Fonte |
|---|---|---|
| ToolSearch **ausente** de `--tools` (ou negado) | Todas, completas | [T] B/C/D/F: `init.tools` lista `mcp__coord__*`; 0 ToolSearch em 12 execuções. Mensagem do binário: "Tool search disabled: ToolSearchTool is not available" |
| ToolSearch presente, servidor sem `alwaysLoad` | Diferidas: só o nome; o schema exige uma chamada ToolSearch | [T] G/H: ToolSearch em 3/3 e 2/2 |
| ToolSearch presente, servidor com `alwaysLoad: true` | Completas | [T] I: 0 ToolSearch em 5 execuções |
| `_meta["anthropic/alwaysLoad"]` por ferramenta | Completa (ou diferida com `false`) | [B] |
| `ENABLE_TOOL_SEARCH=false/true/auto:N/force` | Global | [B] |
| Modelo/provedor sem suporte | Desliga a busca | [B] "Tool search disabled for model" |

Observação: o `init.tools` de G/H já lista os nomes `mcp__coord__*` mesmo quando diferidos; "nome visível" não significa "chamável". Medir sempre pela contagem de `ToolSearch`.

## Custo de descobrir vs. custo de carregar

- **Descobrir** custa no mínimo 1 turno (o modelo chama ToolSearch e espera) e, quando combinado com negação, 2 turnos. Cada turno relê o prefixo inteiro (≈22–35 mil tokens de cache no Haiku). Medido: H − I = **+11,9 mil tokens/missão** (Haiku) e **+14,1 mil** (Sonnet).
- **Carregar** 3 ferramentas compactas custa uma vez no prefixo (cacheado). Medido: I − J ≈ +2,9 mil (Haiku), incluindo descrições e instruções.
- Ponto de equilíbrio: carregar compensa enquanto o schema extra for menor que (turnos de descoberta evitados × prefixo). Com prefixo de ~20 mil tokens, carregar até **~10–20 ferramentas compactas** ainda compensa uma única descoberta evitada. Ferramentas raras (delegação, administração) devem continuar diferidas.

## Ciclo de rejeição (Frente C)

| Métrica (Haiku, mediana) | H: nega + diferido | I: nega + alwaysLoad | E: proxy transparente | J: nativo |
|---|---:|---:|---:|---:|
| Turnos | 5 | 4 | 4 | 3 |
| Turnos acima do nativo | +2 | +1 | +1* | 0 |
| Chamadas de descoberta (total n=3) | 3 | 0 | 0 | 0 |
| Operações negadas e repetidas (total) | 3 | 0 | 0 | 0 |
| Tokens totais | 39.048 | 27.170 | 25.023 | 24.238 |
| Tempo ms | 5.453 | 3.602 | 4.081 | 3.362 |

\* E não tem turno estrutural extra; a mediana de 4 vem de uma execução que fez três Grep (A também varia entre 2 e 3 chamadas).

## Regras derivadas

1. Toda ferramenta que a política obriga deve estar **completa no prompt** antes da primeira chamada (`alwaysLoad` ou ToolSearch ausente).
2. **Remover** em vez de negar: o que a política proíbe sai de `--tools`/`disallowedTools`; negação por hook fica para violação de escopo, com motivo real.
3. Se negar for inevitável, a mensagem deve nomear a ferramenta exata, que já precisa estar carregada (braço I: negação + alwaysLoad → sem ToolSearch).
4. Manter o conjunto quente em 3–5 ferramentas de propósito claro (`search`, `outline`, `read`), com descrição que induza agrupamento.
