# HANDOFF_AGENTE (COMPATIBILITAS 001)

Para quem continuar:
- Comece por `COMPATIBILITAS_001_REPORT.md` e `COMPATIBILITY_MATRIX.md`.
- `proto/compat.py` é a referência do contrato; a matriz em MATRIX é a única fonte de níveis e `scripts/render_matrix.py` regenera o documento.
- Para simular uma homologação, altere MATRIX só dentro de um contexto restaurável (ver `Homologated` nos testes).
- Não trate a projeção homologada como fato: é hipótese.
- Próximo passo útil: um teste real, fora desta pesquisa, do resultado estruturado do Claude Code 2.1.322.
