# Eficiência e integração (NEW-04, NEW-05, integrações)

Detalhes em `checkpoints/CP-003.md`. TelemetryBatcher, OperationResultStore, ShadowCollectiveMemory, Exploratio, cache e deduplicação são código da alpha.3 e não existem no remoto.

- NEW-04: protótipo `prototypes/telemetry_batcher.py`. Críticos (`security`, `authorization`, `budget`, `recovery`) nunca entram no lote. Lote reduz ~40% do tempo total; registro isolado durável em 0,25 s; falha permanente vai para spool e é recuperada 300/300; saída abrupta perde até a fila pendente (40/1000 observacionais, 0/50 críticos). Regras **comprovadas** no protótipo; correção real **dependente da alpha.3**.
- NEW-05: arnês de equivalência com 50 casos Unicode hostis. Pré-filtro seguro: 0 diferenças e 0,140 s → 0,021 s. `lower()`, `casefold()` e divisão por `\n`: **rejeitados**. Busca da alpha.3: **dependente da alpha.3** (rodar o arnês contra ela).
- Integrações: **Bloqueadas**. Nenhum ganho experimental é atribuído ao produto.
