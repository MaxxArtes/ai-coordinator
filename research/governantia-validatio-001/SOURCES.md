# Fontes e procedência · 14/12/2026

| Fonte | Referência | O que permite afirmar |
|---|---|---|
| Main | 66b11903ca2539c347def5171945bf74276f0bdb | Base pública, preservada. |
| CORE EVOLUTION | 89f3b4f5108ad03862566e50d536d1db8af4aadc | 0.7.0a2 em pyproject, documentação do QB002 e opt-in da ponte. Para rodar testes, reconstruímos src/tests do checkout 8161b5b usando os quatro arquivos alterados que tiveram o Git blob conferido. |
| GOV-078 · relatório periódico 123 | Resumo da pesquisa periódica recuperado, 14/12 às 18h06 Cuiabá | Separação Predictor/Oracle/Ledger proposta, seis cenários descritos, sem testes originais. O relatório integral e os artefatos posteriores não foram recuperados nesta sessão. HUMANITAS 001 foi adicionado à pesquisa periódica conforme registro, sem relatório posterior conferido. |
| CONTINUUM | ed73a51921c055991f2c477faf58fa0f83fcdf88, CP-006 | WPS-02 virtual, compensação entre justiça e vazão geral. |
| INTEGRATIO | 794f319257360030e0d77985a9a764c85b2cbacb, CP-002 | ToolBroker real em fixture MCP e ganho de lotes; não prova economia global de tokens. |
| EXPLORATIO/COGNITIO | bf7ad98afdab20dd45e811d8288dfec6a1a65a11, CP-006 | Reconciliação alpha.2, assinatura de resultado experimental, coalescência e atomicidade em SQLite. |
| EFFICIENCY 002 | 5a2cbc3476909019f96cdb6b826c7423642ad204 | Campanhas anteriores de modelos reais e seus próprios recibos; nenhuma chamada nova neste estudo. Não se confunde com QB002. |
| REMOTE LAB 001/002 | MaxxArtes/ai-coordinator-remote-labs, arquivo SHA-256 16701690250c2c6ffe3319cc5eb41d531a3389fc130ff33e99bbc29a7fcd1761, conferido | Relatório histórico de bancada e evolução de autoridade do mediador. Nenhuma reexecução privilegiada. |
| Resource Governor | feature/resource-governor-core@1d170c5b; Windows launch@f2209eb2 | Entradas de branch verificáveis e evidência histórica CONTINUUM. Não implicam integração no Core atual. |
| Adaptive Task Broker | feature/phase4d5-1-2-integration-lab@657479bd | Referência de integração citada no REMOTE LAB. Não comprovamos distribuição no Core atual. |
| Codex Local MCP | MaxxArtes/codex-local-mcp, ref main 4df244fd0c438867e7ef4ca838f37cca687686cf, README/CHANGELOG | 2.4.0 e 19 ferramentas documentados. Estado de serviço, túnel e workers não verificados no Cloud. |
| STABILITAS / CONSOLIDATIO CORE / INTEGRITAS / FIRMITAS / FINALIS | Trechos dos relatos locais e referência fornecida | FIRMITAS anterior informa 13 correções e 15/16, p99 260,82 ms vs teto de 250 ms. A referência mais nova fornecida pelo responsável informa 15/15 e 16/16. As contagens podem corresponder a campanhas sucessivas. Sem artefato novo verificável, ambas ficam como registros datados. Trecho FINALIS indica ensaio benigno da ponte e recuperação, sem homologação de workers. |

feature/consolidatio-core-001 retornou 404; a011304 não foi resolvido pelo GitHub (422). Os documentos oficiais DEVELOPMENT_DASHBOARD.md, STRUCTURAL_DEFECT_REGISTER.md, PRODUCT_VISION.md, MASTER_IMPLEMENTATION_BACKLOG.md, RESEARCH_IMPLEMENTATION_MATRIX.md e SECURITY_REGRESSION.md não foram encontrados nos ramos consultados ou como arquivos independentes nos resultados acessíveis. STATUS_AGENTE.md e HANDOFF_AGENTE.md foram recuperados de CORE EVOLUTION, CONTINUUM e EXPLORATIO. Os nomes fornecidos pelo responsável orientam a matriz. Os denominadores não recuperados não recebem percentuais.

[Core](https://github.com/MaxxArtes/ai-coordinator/tree/89f3b4f5108ad03862566e50d536d1db8af4aadc/docs/core-evolution-001) · [Remote Lab](https://github.com/MaxxArtes/ai-coordinator-remote-labs/tree/main/remote-lab-001-002) · [MCP](https://github.com/MaxxArtes/codex-local-mcp)

Verificação posterior do snapshot público: compare 8161b5b→89f3b4f identificou quatro arquivos relevantes de src/tests alterados. A árvore reconstruída conferiu **119/119 blobs de src/tests** contra GitHub. Testes puderam usar esse snapshot sem desabilitar validação TLS para Git. REMOTE LAB: além do SHA externo, 33 entradas do manifesto do tar foram conferidas sem executar o código. No ramo de Resource Governor, 8 testes passaram e um Windows-only foi ignorado.

No ramo 657479bd, ATB significa **Adaptive Transition Buffer**, protocolo de transição, conforme docs/atb-specification.md. Ele não foi tomado como evidência de um componente chamado Adaptive Task Broker. Escopo oficial ou fonte adicional desse nome permanece em aberto.

## Continuidade · 15/12/2026

GOV-084: resumo recuperado do relatório periódico 128 confirma hipótese de capacidade humana limitante. O texto completo e evidência humana do relatório não foram recuperados. Continua diferença entre hipótese, estudos públicos e simulação.

O relato local mais novo associa a ativação da 0.7.0a3 a b427e5f, 16/16 estruturais, 16/16 estabilidade, SECURITAS 001 com 18 critérios registrados e 20/21 casos adversariais. A falha resume no Windows e esses totais seguem sem reteste neste laboratório. A branch consolidatio e b427e5f não puderam ser resolvidos no GitHub. Os resultados apenas fazem referência a dados informados, sem acesso à instalação ou às credenciais.

QB002 e EFFICIENCY públicos: recontados na origem pinada em data/cp3. Os 38 registros projetados têm somente estatísticas necessárias. Sem chamadas novas a modelos nem inclusão de prompts ou credenciais.

## Referências de implementação consultadas no reteste

- [SQLite WAL](https://www.sqlite.org/wal.html). O checkpoint respeita snapshots em leitura, e o WAL tem um escritor por vez. Referência para interpretar VA-05/06, sem extrapolar o benchmark local.
- [Google SRE, falhas em cascata](https://sre.google/sre-book/addressing-cascading-failures/). Relaciona filas, prazos, sobrecarga e retries. Referência para comparar contadores de ingresso e latência integral em DI-03.
- [Anthropic cache de prompt](https://platform.claude.com/docs/pt-BR/build-with-claude/prompt-caching) e [OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/methods/retrieve). Contratos de campos do protótipo TE-02.
