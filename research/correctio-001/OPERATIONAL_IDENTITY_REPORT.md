# Identidade operacional (com base em MODULARITAS CP-006 e CP-012)

Detalhes em `checkpoints/CP-004.md`, laboratório `labs/runtime_identity_lab.py`.

- **Risco reproduzido**: alpha.2 e cópia corrigida declaram `0.7.0a2`, mas o digest do payload difere em 6 arquivos. `__version__` não distingue um build vulnerável de um corrigido.
- **Portão prototipado**: compara o payload carregado com um manifesto esperado. Relatório "corrigida" com operação rodando alpha.2 → `SAME_VERSION_DIFFERENT_PAYLOAD`, capacidades com efeito negadas. **Promissora**: falta assinar o manifesto fora do wheel e integrar antes de expor capacidades.
- **Migração do ledger (NEW-01)**: atualização sobre ledger com duplicata recusa iniciar (fecha em falha); ledger limpo ganha índice único; rollback para a alpha.2 mantém o bloqueio.
- **Dependências opcionais**: sem `mcp`, `regex` e `re2` o núcleo importa; com NEW-02, `regex=True` falha fechado.
- **Schema**: o banco não tem campo de época; a regra de recusar época antiga (CP-012) fica **Bloqueada** até existir.
- Distribuição offline e update/rollback de instalação real: não executados nesta campanha.
