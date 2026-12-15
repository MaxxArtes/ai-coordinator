# Endurecimento do MCP independente

Detalhes em `checkpoints/CP-004.md`. O pacote opcional `mcp` não foi instalado; um stub em `labs/mcp_stub` substitui o SDK. Isto é MCP 2.4.0 do núcleo, não a extensão UNIVERSALIS.

| Verificação | alpha.2 | Com patch |
|---|---|---|
| 8 primeiras chamadas simultâneas | 3–5 negadas, época 4–7 (5/5) | 0 erros, época 1 (5/5) |
| Expiração | Negada (`session_expired`) | Igual |
| Revogação sob carga | 0 operações gravadas depois; 1 chamada em voo concluída | Igual |
| Dois clientes, duas sessões | Isolados | Igual |
| Segundo servidor na mesma sessão | Cerca o primeiro | Igual |
| Encerramento | Coordinator nunca fechado | Fecha em `atexit` (não verificado) |

- Patch `patches/mcp_runtime_init_lock.patch`: **Comprovada experimentalmente** (teste com mutação; suíte completa igual à base).
- Paralelismo real do SDK `mcp` 2.x: não verificado; instalar o SDK precisa do sim do dono.
- Credenciais: o filtro de ambiente não protege o Windows Credential Manager contra processo do mesmo usuário. Exige conta separada ou AppContainer: **Dependente de homologação operacional**. Testes usaram só credenciais sintéticas.
- Instalação: não testada (proibido atualizar instalação operacional).
