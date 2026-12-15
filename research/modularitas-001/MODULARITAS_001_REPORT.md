# MODULARITAS 001 · Relatório de pesquisa

O Core público 0.7.0a2 funcionou em instalação limpa mínima Linux e foi operado com CLI, API e uma aplicação Node sem iniciar agentes. Recomenda-se consolidar o contrato de consultas e operações com efeito e identificar builds antes de separar novos pacotes. O percentual de 73% foi informado na missão. O painel oficial, a candidata 0.7.0a3 e os identificadores e denominadores aplicáveis não estavam disponíveis para validação. Nenhuma porcentagem foi recalculada.

| Decisão | Evidência | Estado |
|---|---|---|
| Core Python com extra opcional MCP, plugins distribuídos separadamente | Wheel instalável sem MCP e sem agentes; nenhuma necessidade do Desktop | Viável no recorte Linux, instalação completa pendente |
| Contratos explícitos de operação | CLI resume reconcilia, API e callback MCP consultam. 24 contendas de checkpoint preservaram a revisão | Evidência para implementação |
| Identidade composta | Mesmo nome e versão, payload e digests distintos após instalação | Necessário para atualização e negociação |
| SDK fino delegando ao Core | Node reproduziu resposta de rotas via processo persistente com menor latência no laboratório | Promissor, distribuição/TS/HTTP pendentes |
| Corte de versão por staging e ponteiro | 36 casos POSIX com interrupção controlada, validação e volta ao anterior | Prova de conceito, falta migrador e garantia Windows |
| Publicar SDK genérico pelo plugin atual | Pacote OpenCode exporta TypeScript e usa dependência latest. Instalação em cache vazio falhou offline | Rejeitar como SDK genérico nesta forma |

## Proveniência

- [GOVERNANTIA + VALIDATIO + HUMANITAS e CP-001–006](https://github.com/MaxxArtes/ai-coordinator/tree/4cbedc2ae64f117ace1c9807bdbd1f064a5b8a3d/research/governantia-validatio-001). Conferidos os hashes publicados; recuperadas matrizes, instrução 11, protocolos, dados e relatórios disponíveis.
- [CORE EVOLUTION, fonte pública alpha.2](https://github.com/MaxxArtes/ai-coordinator/tree/89f3b4f5108ad03862566e50d536d1db8af4aadc). Projeção de 58 blobs para execução e empacotamento em cópia descartável, verificados contra Git. [Baseline estável](https://github.com/MaxxArtes/ai-coordinator/tree/678e0f6dd8f1e8c2aaf3a88210a1f1a02f318f73).
- [INTEGRATIO](https://github.com/MaxxArtes/ai-coordinator/tree/794f319257360030e0d77985a9a764c85b2cbacb/research/integratio-001). Integração de ferramentas, identidade e evidência de mediação como controles reutilizáveis. O trabalho anterior não demonstrou paridade universal.
- CONSOLIDATIO, FIRMITAS e SECURITAS foram reconciliados com os registros do CP-006 e relatos históricos disponíveis. Relatos da ponte CONSOLIDATIO 2.4.0 distinguem sua instalação independente. Nenhuma validação nova da ponte ou da SECURITAS. Branch de consolidação retornou 404. A divergência 0.7.0a3 da UNIVERSALIS segue relatada, sem obter as duas instalações operacionais.
- Os registros GOV-078 e GOV-084 previamente recuperados são referências de escopo, sem promoção de hipóteses a requisitos. Continuidade dos relatórios periódicos além do material disponível ficou em aberto.

**Entrega para implementação** [Instruções para o agente local](NEXT_IMPLEMENTATION_INSTRUCTIONS.md) · [Contratos](UNIVERSAL_OPERATION_CONTRACT.md) · [Matriz de critérios](MODULARITY_CRITERIA_REGISTER.md) · [Resultados e dados](MODULARITY_EXPERIMENTAL_RESULTS.md) · [Reprodução](HANDOFF_AGENTE.md).

## CP-002 · Os dois limites confirmados

O laboratório separou duas validações. Seis sessões MCP 1.29 negociaram stdio e preservaram estado no adaptador de consulta, com SDK interno 2.x ainda pendente. Seis travessias de esquema 0.6.1↔0.7.0a2 preservaram estrutura de SQLite e funcionaram no fluxo de checkpoint, em versões com schema físico idêntico. Portanto não há evidência de reversão de uma migração estrutural. [CP-002](checkpoints/CP-002.md)

## CP-003 · Receita reproduzível para o sdist

Na projeção testada e com a toolchain fixa, normalizar metadados do sdist preservou os 59 arquivos e produziu dois arquivos compactados idênticos. O wheel reconstruído conservou o hash original. A medição de primeiro uso do leitor persistente não mostrou ganho; a vantagem ficou nas consultas repetidas. Isso favorece wrapper simples para uso eventual e processo persistente quando o perfil justificar. [CP-003](checkpoints/CP-003.md)

## CP-004 · Migração real, MCP 2.x interno e pacote sem Python instalado

Continuidade após a interrupção da sessão anterior. O servidor MCP interno da alpha.2 funcionou com o SDK 2.3.0 real via stdio, com consulta sem efeito e criação concorrente consistente. A migração 0.5.1 → 0.6.1 adicionou uma tabela e resistiu a 31 interrupções, mas a 0.5.1 grava no banco migrado sem recusar. Um pacote com CPython relocável rodou sem nenhum Python do sistema, e o cutover com releases reais recusou rollback incompatível e artefato adulterado. [CP-004](checkpoints/CP-004.md)

## CP-005 · Identidade verificável, contrato tipado, Desktop e portabilidade

Um manifesto de payload publicado distinguiu build limpo, build de mesma versão com conteúdo diferente e adulteração local, o que a versão e o RECORD sozinhos não fazem. CLI, API, MCP 2.3.0 e Node entregaram a mesma tarefa, e tipos TypeScript gerados de uma resposta do Core passaram nos positivos e recusaram os negativos; os tipos escritos à mão e a tipagem atual do cliente falharam. O Desktop concentra o acesso ao host em uma função com 17 comandos, e 84% das linhas são reutilizáveis na Web. Portabilidade para Windows e macOS segue sem execução real. [CP-005](checkpoints/CP-005.md)

## CP-006 · Consulta separada, interpretadores e limpeza do cutover

Uma abertura somente leitura que reaproveita as consultas do próprio Store respondeu igual à API, funcionou em disco somente leitura e não esperou o escritor, enquanto a abertura atual do Core esperou 3,1 s. Os testes do Core passaram em Python 3.12, 3.13 e 3.14; em 3.11 o import de cryptography impediu a coleta. A coleta de resíduos no cutover fechou a pendência de interrupção do CP-004. Instruções, registro de critérios, plano de homologação e estratégia de rollback foram atualizados. [CP-006](checkpoints/CP-006.md) · [Instruções](NEXT_IMPLEMENTATION_INSTRUCTIONS.md)

## CP-007 · Correções mínimas no Core, sem reescrita

Um patch de quatro arquivos aplicado a uma cópia da alpha.2 resolveu, medido, quatro negativos anteriores: Python 3.11 voltou a passar os 79 testes do Core, a API deixou de carregar CLI e cryptography, o zipapp passou a funcionar e a consulta somente leitura deixou de esperar o escritor. Os testes seguiram passando em 3.12, 3.13 e 3.14. A evidência indica que a dimensão não exige reescrever o Core. [CP-007](checkpoints/CP-007.md)

## CP-008 · Suíte completa do produto com o patch mínimo

A suíte inteira do produto (1.333 testes) deu o mesmo resultado na alpha.2 original e com o patch do CP-007: 1.276 aprovados, 55 pulados e as mesmas duas falhas de ambiente. O MCP interno com SDK 2.3.0 repetiu o M13 sobre o Core corrigido. [CP-008](checkpoints/CP-008.md)

## Fechamento desta continuidade

Resolvido experimentalmente: migração entre schemas diferentes com interrupção, MCP interno com o SDK 2.x do produto, distribuição offline sem Python instalado, atualização e rollback com releases reais, identidade de build verificável por manifesto, contrato CLI/API/MCP/Node com tipos gerados, separação entre consulta e reconciliação, reuso do Desktop na Web (estático) e um caminho de correção sem reescrever o Core, validado pela suíte completa.

Continua pendente: alpha.3 (não disponível), Windows e macOS em execução real, wheels originais das dependências baixados e verificados, build e e2e do Desktop/Web, assinatura e SBOM de fornecedor, painel oficial com IDs e denominador. O estado informado de 73% não foi recalculado.


## CP-009 · 15/12/2026 12:35 Cuiabá (16:35 UTC)

Campanha estendida com autorização do Maxx para baixar os wheels originais do PyPI. M25: 34 wheels de 28 pacotes, todos com hash igual ao PyPI, 22 com atestado de origem. Instalação offline com hashes passou no Core mínimo (3.11 e 3.13), no completo com MCP (3.13) e no Python embutido movido de pasta (3.14). Seis controles negativos falharam fechado; o caso adulterado e relockado só foi pego pela verificação independente. [Checkpoint](checkpoints/CP-009.md)

## CP-010 · 15/12/2026 12:37 Cuiabá (16:37 UTC)

M26: leitura somente leitura sob escrita contínua sem erros e com 3 vezes mais vazão; guarda de época de schema recusa a 0.5.1 diante de banco mais novo, enquanto o controle sem guarda abre. M27: 7 das 8 ferramentas MCP padrão rodam sem rede; só delegate_to_worker pode consumir cota. Instruções consolidadas com a tabela do que está comprovado e do que exige homologação. Estado informado de 73% preservado. [Checkpoint](checkpoints/CP-010.md)

## CP-011 · 15/12/2026 12:38 Cuiabá (16:38 UTC)

M28: o conjunto fixado existe com hashes conferidos para Windows amd64 e macOS arm64. O Python 3.12 passou offline com wheels cp312 no lock. O cryptography 50.0.1 não tem wheel para Mac Intel; a 48.0.1 (universal2) resolve. Estado informado de 73% preservado. [Checkpoint](checkpoints/CP-011.md)

## CP-012 · 15/12/2026 12:39 Cuiabá (16:39 UTC)

M29: quatro leitores somente leitura fizeram 21.136 leituras sem erro enquanto a alpha.2 migrava um banco da 0.5.1 (tabela nova, assinatura diferente). Estado informado de 73% preservado. [Checkpoint](checkpoints/CP-012.md)
