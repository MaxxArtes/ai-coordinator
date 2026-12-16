# Próximas instruções (SYNTHESIS 001)

1. Resolver D1 a D4 com o Maxx (alpha.3 acessível, definições da VERITAS, código MCP RC4, bancada Windows). Sem isso, nenhuma prioridade sai do Linux da nuvem.
2. Rodar a auditoria independente (`AUDIT_PLAN.md`) antes de integrar qualquer coisa.
3. Integrar na ordem P1 → P7 de `INTEGRATION_PLAN.md`, uma por candidata, cada uma com aceite e rollback próprios.
4. Manter `data/evidence_ledger.csv` como registro único: cada nova homologação vira uma linha com tipo, plataforma e commit.
