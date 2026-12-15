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
