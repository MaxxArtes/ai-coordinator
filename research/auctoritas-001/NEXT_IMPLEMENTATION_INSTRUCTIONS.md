# AUCTORITAS 001 · próximas instruções

Nada aplicado ao produto. Requer autorização do Maxx.

1. **Diagnóstico local do RC4** (seção do relatório), feito pelo Maxx ou com ele, só leitura. Critério: saber qual camada bloqueia (Coordinator, hook ou Claude Code) e por quê.
2. **Emissão decidida no servidor** (`bridge.open_session`): recusar `opened_by` com agente ou cadeia indeterminada (`claude`, `codex`, `opencode`, com `.exe`). Teste: os casos A2/A3 do corpus.
3. **Operador e conta na sessão**: colunas novas, preenchidas pela sessão autenticada do operador (SESSIONIS O5); tabela de homologações (operador, projeto, conta, tipo) com revogação. Testes: A4–A7, A11, A12, A16.
4. **Lista de arquivos sensíveis** na leitura da ponte (`.env`, chaves, `.git/config`, diretório privado). Teste: A19, A20.
5. **Envio futuro**: aprovação de uso único ligada a digest, sessão e TTL. Testes: A24–A30.
6. Portar `scripts/e1_corpus.py` e `scripts/e2_fuzz.py` contra o código real, atrás de flag desligada por padrão; rodar em Windows/alpha.3 antes de ligar.

Rollback: flag desligada volta à emissão atual; colunas novas são opcionais e podem ficar vazias.
