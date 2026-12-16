# Próximas instruções de implementação (COMPATIBILITAS 001)

Nada aqui autoriza mudança na main, no runtime operacional, no MCP ou nos percentuais oficiais. São propostas para revisão humana.

1. **Matriz como dado versionado.** Levar a matriz para um arquivo de configuração lido pelo coordenador, com (agente, versão, capacidade, nível, fonte, data). Versão fora da lista vale 0. Aceite: teste que `2.1.399` e `2.x` recusam despacho.
2. **Ignorar capacidade declarada.** O handshake do adaptador só registra a declaração. Aceite: adaptador que declara tudo continua recusado sem homologação.
3. **Fencing, deduplicação, sequência e validação por mensagem**, sempre, mesmo com capacidade confirmada. Aceite: os quatro braços de ablação de E2 reproduzidos em testes de integração.
4. **Homologações que destravam autonomia, por ordem:** no Claude Code, `structured_result`, `state_query` e `cancel` (nessa ordem). Depois MCP stdio do Codex e do OpenCode. AGY só depois de existir um transporte. Cada homologação: teste real na versão exata, em Windows e macOS separados, com registro de evidência.
5. **Quarentena automática:** se uma capacidade confirmada falhar em produção (ex.: resultado inválido), rebaixar a 0 para aquele agente e versão até nova homologação.
6. **Revisão humana** sempre que o plano der `human_review` ou `uncertain_to_review`, alinhado à regra de incerteza acima de 20%.

Rollback: a matriz é só dado; voltar à versão anterior do arquivo restaura o comportamento. Sem migração de estado.
