# Dados, scripts e resultados de laboratório

| ID | Dados | Script | Tipo |
|---|---|---|---|
| M01/M03 | [package](data/package.json) | [package_lab](experiments/package_lab.py) | Instalação real, wheel/sdist, hash lock e identidade instalada |
| M02 | [Python 3.12](data/consistency.json), [Python 3.13](data/consistency-python313.json) | [consistency](experiments/consistency.py) | CLI/API reais, MCP callback dublê, 32 casos |
| M04 | [Node](data/node.json) | [node_lab](experiments/node_lab.py), [benchmark](experiments/benchmark.mjs) | 24 pares de consultas reais a Core |
| M05 | [Activation](data/activation.json) | [activation_lab](experiments/activation_lab.py) | 36 casos de processo local POSIX e arquivos sintéticos |
| M06 | [npm](data/npm.json) | [npm_lab](experiments/npm_lab.py) | Construção real offline, tentativa de resolução negativa |
| Proveniência | [Referências](data/sources.json) | [Verificador](experiments/verify.py) | Manifesto da pesquisa e integridade de dados |

O tempo das chamadas reais pode variar. Repetições de ativação/consistência são casos determinísticos com concorrência na aplicação; identidade do vencedor pode variar. Não há RNG no protocolo. O benchmark Node mede latência em um host Linux sem concorrência de produção. Reproduzir na arquitetura alvo antes de usar números como SLO.

| ID | Dados | Script | Tipo |
|---|---|---|---|
| M07 | [MCP stdio](data/mcp-transport.json) | [transporte](experiments/mcp_transport.py) | SDK 1.29.0 real, adaptador de laboratório, seis sessões |
| M08 | [schema](data/schema.json) | [schema lab](experiments/schema_lab.py) | Seis travessias de versão de banco, com controle sintético |
| Inventário | [SBOM](data/sbom-lab.cdx.json) | [gerador](experiments/sbom.py) | CycloneDX da instalação observada, sem feed SCA |

- M09 · [Dados do sdist normalizado](data/sdist-normalization.json) e [script](experiments/repro_sdist.py). Preservação de 59 arquivos e round-trip para wheel.
- M10 · [Medições de primeiro uso e RSS](data/rss.json) e [script](experiments/rss_lab.py). Seis pares Linux, mesmo objeto de resposta.

| ID | Dados | Script | Tipo |
|---|---|---|---|
| M11 | [migração](data/migration.json) | [migration_lab](experiments/migration_lab.py) | 0.5.1 → 0.6.1 → alpha.2, downgrade, backup e 31 SIGKILL |
| M12 | [independência](data/independence.json) | [independence_lab](experiments/independence_lab.py) | Grafo AST e execuções 3.11–3.13 com mcp/cryptography bloqueados |
| M13 | [MCP SDK 2](data/mcp-internal-sdk2.json) | [mcp_internal_lab](experiments/mcp_internal_lab.py) | Servidor interno real, stdio, 6 sessões e concorrência 2/4/8 |
| M14 | [distribuição](data/distribution.json) | [distribution_lab](experiments/distribution_lab.py) | Builds duplos, pacote com CPython 3.14 relocável, zipapp |
| M15 | [cutover](data/cutover.json) | [cutover_lab](experiments/cutover_lab.py), [protótipo](prototypes/cutover.py) | Instalação, atualização, rollback, 21 interrupções, leitores e ativadores |
| M16 | [identidade](data/identity.json) | [identity_lab](experiments/identity_lab.py), [protótipo](prototypes/build_identity.py) | Manifesto de payload e digest de contrato |
| M17 | [contrato](data/contract.json) | [contract_lab](experiments/contract_lab.py) | CLI/API/MCP/Node e tsc --strict com tipos gerados |
| M18–M19 | [superfície](data/surface.json) | [surface_lab](experiments/surface_lab.py) | Reuso Desktop → Web e varredura de portabilidade |
| M20 | [consulta](data/query.json) | [query_lab](experiments/query_lab.py), [protótipo](prototypes/readonly_query.py) | Consulta × reconciliação, armazenamento somente leitura, disputa com escritor |
| M21 | [interpretadores](data/interpreters.json) | [interpreter_lab](experiments/interpreter_lab.py) | 82 testes do próprio Core em 3.11, 3.12, 3.13 e 3.14 |
| M22 | [limpeza](data/cutover-gc.json) | [cutover_gc_lab](experiments/cutover_gc_lab.py) | 14 interrupções e nova tentativa com coleta de resíduos |
| M23 | [patch mínimo](data/core-patch.json) | [patch_lab](experiments/patch_lab.py), [patch](prototypes/core_minimal.patch) | Quatro correções locais em cópia da alpha.2, testes do Core em 3.11–3.14 |
| M25 | [wheels](data/wheels.json), [lock-full](data/lock-full.txt), [lock-core](data/lock-core.txt) | [wheels_lab](experiments/wheels_lab.py) | Wheels originais do PyPI, procedência, instalação offline mínima, completa e embutida, seis controles negativos |
| M26 | [concorrência e guarda](data/concurrency-guard.json) | [concurrency_guard_lab](experiments/concurrency_guard_lab.py), [schema_guard](prototypes/schema_guard.py) | Leitura somente leitura sob escrita contínua; recusa de binário antigo e de banco estranho |
| M27 | [MCP sem cota](data/mcp-quota.json) | [mcp_quota_lab](experiments/mcp_quota_lab.py) | Ferramentas MCP padrão sem rede; classificação de consumo de cota |
| M28 | [plataformas](data/platforms.json), [lock-core-312](data/lock-core-312.txt) | [platform_lab](experiments/platform_lab.py) | Wheels conferidos para Windows, macOS arm64 e Intel; Core mínimo offline no 3.12 |
| M29 | [leitores na migração](data/migration-readers.json) | [migration_readers_lab](experiments/migration_readers_lab.py) | 4 leitores somente leitura enquanto a alpha.2 migra um banco 0.5.1 |

Tempos de M13, M20 e M21 vêm de um único host Linux e servem para comparação relativa, não como meta de desempenho.

