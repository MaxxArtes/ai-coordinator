# SESSIONIS 001 · próximas instruções

Nada aplicado ao produto. Requer autorização do Maxx e diagnóstico local do RC4 (ausente no repositório).

1. **Diagnóstico local (PC do Maxx, feito por ele ou com ele):** onde o RC4 guarda hoje o estado da sessão, se o TOTP é pedido por mensagem e se algum identificador aparece em conversa, log ou memória. Critério: nenhum segredo encontrado nesses lugares.
2. **Sessão O5 no servidor MCP**, atrás de flag desligada por padrão: tabela de sessões com SHA-256 do identificador, vínculo operador + instância do cliente, TTL ocioso 120 min / absoluto 12 h, revogação por sessão e por operador, rotação sem janela, contador anti-replay e HMAC por requisição.
3. **Aprovação de execução/liberação:** TOTP verificado no servidor → aprovação de uso único ligada a sessão, digest da ação e escopo, TTL 5 min. Nunca reutilizar o código no mesmo passo; bloqueio após 5 erros.
4. **Armazenamento:** segredo TOTP e chave da sessão no cofre do sistema (o `desktop/auth/vault.py` já cifra por perfil). Nada disso no GitHub, na memória textual, em logs ou na conversa; manter o redator de log.
5. **Desktop:** acrescentar TTLs e vínculo ao `DesktopAuthorizer` e tirar o nome do perfil de dentro do token.
6. **Testes antes de ligar:** `tests/test_sessionis.py` adaptado ao código real + corpus `scripts/e1_attacks.py` contra o servidor real em Windows (alpha.3).

Rollback: desligar a flag volta ao fluxo atual; a tabela nova pode ser apagada sem afetar nada (sessões ativas simplesmente expiram).
