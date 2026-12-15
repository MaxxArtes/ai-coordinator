# Instruções para o próximo agente

- Ramo: `research/cloud/correctio-001`. Não alterar `main`, instalações operacionais nem ramos auditados.
- Reproduzir: `git archive 89f3b4f | tar -x -C /tmp/cx` e `git apply research/correctio-001/patches/<x>.patch`; rodar com `PYTHONPATH=/tmp/cx/src` **sem** `-I`; conferir `ai_coordinator.__file__` em toda medição.
- Testes da pesquisa: `pytest research/correctio-001/tests` com o patch correspondente; cada um deve falhar sem o patch.
- Pendências que precisam do dono: aprovar `regex` como dependência; instalar o SDK `mcp` para testar paralelismo real; decidir DEF-06 e DEF-14.
- Com a alpha.3 disponível: rodar `labs/new05_search_equivalence_lab.py` contra a busca otimizada; aplicar as regras de NEW-04 ao TelemetryBatcher real; reproduzir NEW-01..03 nela antes de declarar resolvido.
- Conferir a correspondência entre os itens daqui e as definições da VERITAS, que não estão no repositório.
- Plataformas: seguir CROSS_PLATFORM_VALIDATION_PLAN.md em máquinas reais.
- Só credenciais sintéticas; nenhuma API paga; não aumentar percentuais oficiais.
