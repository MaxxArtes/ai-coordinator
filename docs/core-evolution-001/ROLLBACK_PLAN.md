# Retorno à versão de referência

A branch mantém histórico separado da `main`. Use o checkout `66b1190` ou o runtime `0.6.1` para voltar ao comportamento de referência. Os primeiros commits não exigem migração de esquema. Autorizações rejeitadas por ausência de registro devem ser reemitidas pelo supervisor.

Qualquer promoção futura deve registrar o artefato e o commit, testar a restauração do armazenamento e preservar os logs e os estados das missões em andamento.

## Ponte experimental

A ponte só existe com `AI_COORDINATOR_EXPERIMENTAL_BRIDGE=1`. Sem a flag, a CLI recusa `bridge` com `disabled` e o servidor MCP lista apenas as ferramentas da 0.7.0a1.

1. Revogue as sessões abertas: `ai-coordinator bridge revoke --session <id>`. Isso revoga também a capability do servidor MCP vinculado.
2. Reconcilie operações pendentes: `ai-coordinator bridge reconcile --session <id>`. Operações `indeterminate` exigem revisão antes de qualquer nova execução.
3. Desligue a flag e reinicie o agente. O plugin volta a expor somente as ferramentas anteriores.
4. Preserve `bridge_sessions`, `bridge_operations` e `tool_broker_audit`. As tabelas são aditivas, e a versão anterior as ignora.
5. Volte ao commit `02694f0` se a mudança do Broker (`correlation_id` opcional e limites do lote) precisar sair. As duas mudanças mantêm os padrões anteriores quando os parâmetros novos não são usados.
