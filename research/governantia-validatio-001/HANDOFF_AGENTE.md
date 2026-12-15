# Handoff da pesquisa

Partir do último checkpoint em research/cloud/governantia-validatio-001. O ensaio é autocontido e só usa biblioteca padrão em Linux. No diretório de pesquisa:

    python3 -m unittest discover -s tests -v
    python3 -m experiments.reproduce --output /tmp/gv-reproduction
    python3 -m experiments.reproduce --verify

Para reteste dirigido do produto, usar checkout 89f3b4f5108ad03862566e50d536d1db8af4aadc e ambiente Python 3.12+ com pytest e dependências locais:

    PYTHONPATH=src python3 -m pytest -q -rs tests/test_trajectory_predictor.py tests/test_invariants_and_resource_ledger.py tests/test_core_evolution_bridge.py

Resource Governor: checkout 1d170c5b675548469e311525bf7f1d18f2123870 e PYTHONPATH=src python3 -m pytest -q -rs tests/test_resource_governor.py. MCP opcional e casos Win32 poderão ficar indisponíveis no Cloud. Nunca substituir a instalação compartilhada para rodar estes ensaios. Campanha de tokens reais exige autorização explícita.

Ordem sugerida: recuperar painel oficial e a011304, refazer gate alpha.3 e workers, validar fronteira Predictor/Oracle/Governor/Ledger sob carga, instrumentar processamento e estudar entrega com memória verificada. HUMANITAS é pesquisa preparatória. [12 instruções](NEXT_IMPLEMENTATION_INSTRUCTIONS.md) · [Painel de evidência](ROADMAP_VALIDATION_MATRIX.md) · [Fontes](SOURCES.md)

Para separar hipótese de implementação existente, reproduzir o probe composto GOV-078 do Core público a partir deste diretório:

    PYTHONPATH=/checkout/alpha2/src python3 -m experiments.core_composition

## Continuidade a partir do CP-004

No diretório de pesquisa, use os comandos abaixo. Os quatro conjuntos simulados e a auditoria pareada são determinísticos. SQLite, memória, empacotamento e resume requerem novas medições locais; seus tempos variam.

    python3 -m experiments.cp4_reproduce
    python3 -m experiments.cp4_sqlite_writers > /tmp/gv-va05.json
    python3 -m experiments.cp3_sqlite > /tmp/gv-va04.json
    python3 -m experiments.cp3_memory > /tmp/gv-cm02.json
    PYTHONPATH=/checkout/alpha2/src python3 -m experiments.cp4_resume_semantics > /tmp/gv-pr03.json
    python3 -m experiments.cp3_product --alpha /checkout/alpha2 --stable /checkout/stable

Próximo lote útil: rodar campanha de pareamento com formatos de carga distintos, testar o contrato resume na candidata homologável, executar escritor único com entradas sustentadas e deadline de flush, e obter telemetria real de uma ablação de tokens autorizada. Preservar o estado das filas antes da admissão ao estudar GOV-084. Ler [retestes e limitações](CP004_RESULTS.md).
