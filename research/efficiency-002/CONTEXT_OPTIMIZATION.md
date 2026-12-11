# Otimização de contexto

## Onde estão os tokens (medição real, Claude Code 2.1.345)

1. **Prompt fixo** (sistema + schemas de ferramentas) domina tarefas curtas: ~22,8 mil tokens de cache nos braços com 4 ferramentas nativas (Haiku). Sem nenhuma ferramenta embutida e só 3 MCP (`--tools ""`, braço D), o cache lido caiu para **13,4 mil**: −30% no total da tarefa. **Cada turno extra relê esse prefixo inteiro** — é por isso que o modo mediado local (5 turnos) quase dobrou os tokens mesmo com resultados de ferramenta pequenos. A conta que importa é `turnos × prefixo`, não o tamanho do resultado.
2. Na sessão herdada sem isolamento (plugins e conectores do usuário), o prefixo foi ~58 mil tokens numa leitura trivial. Para missões, isolar (`--strict-mcp-config`, `--setting-sources`, `--disable-slash-commands`) vale mais que qualquer compactação de resultado.
3. Resultados de ferramenta: relevantes em saídas longas (logs, leituras integrais), marginais em buscas.

## Técnicas avaliadas

| Técnica | Evidência | Resultado | Recomendação |
|---|---|---|---|
| Remover ferramentas não usadas do prompt | [T] braço D | −30% tokens totais vs nativo (Haiku) | Perfil por missão; `--tools` mínimo |
| Evitar turnos de descoberta/rejeição | [T] H vs J | +60% (Haiku) / +138% (Sonnet) quando há rejeição + ToolSearch | Prioridade 1 |
| Leitura seletiva (intervalos) | [T] `read` com lote; CP-002 | 98,5% menos payload que leitura integral (integratio) | Manter; `outline` → `read` por intervalo |
| Índice AST (outline) | [T] `format_compare` | outline compacto 2.019 B vs arquivo 8.112 B (−75%) | Expor `outline` em lote (até 8 arquivos/chamada) |
| Formato compacto vs JSON | [T] `format_compare` | −32% a −62% vs JSON com envelope do Broker | Texto orientado a linha no `content`; JSON completo em `structuredContent` opcional |
| Agrupamento de operações | [T] `read` aceita 1–8 intervalos; CP-002: −61,8% latência | Menos chamadas; o modelo nem sempre agrupa sozinho | Descrição da ferramenta explicita "ONE call" |
| Compressão de logs (Bash) | [T] `bench_bash.py` | resultado da ferramenta 26.256 B → 239 B; tokens totais −49%, sem cache −91%; log integral preservado | Reescrita `updatedInput`; ver ressalvas abaixo |
| Referências a resultados anteriores / dedup | [D] | não medido | `read` devolver `sha256` por intervalo; repetição idêntica na mesma sessão → "unchanged since call N" |
| Cache por versão | [D] | não medido | chave = (path, mtime_ns, size, sha256); invalidação por Ledger |
| Contexto progressivo / prefetch de situação | [D] padrão ARTEX `graph_overview prefetch` | não medido | Coordinator entrega no `SessionStart` (hook `additionalContext`) um resumo da tarefa ≤ 1 KB, em vez de o modelo chamar `bootstrap_project` |

## Contratos MCP preservados

- Resultado em `content` de texto (compacto) é válido no MCP; nada no transporte muda. Para consumidores que querem estrutura, publicar `outputSchema` + `structuredContent` em paralelo — atenção: o Claude Code pode enviar ambos ao modelo; medir antes de habilitar.
- Os envelopes do Broker (`correlation_id`, `duration_ms`, `status`) **não precisam ir ao modelo**: ficam no SQLite. O adaptador entrega só o resultado. Isso sozinho cortou ~20% do JSON.

## Ressalva sobre compactação de saída

O compactador colapsa linhas que só diferem em números. Isso é seguro para progresso, mas pode esconder diferença relevante (por exemplo, `FAIL test_3` entre `ok test_1..N`). Regra mínima adotada: stderr nunca é colapsado; códigos de saída preservados; log integral recuperável por caminho + sha256. Antes do produto: nunca colapsar linhas com `error|fail|warn|traceback` e manter as K primeiras/últimas.
