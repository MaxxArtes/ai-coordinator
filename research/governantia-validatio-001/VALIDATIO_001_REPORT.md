# VALIDATIO 001

O snapshot público mais recente examinado é 0.7.0a2 (89f3b4f). Quatro arquivos src/tests alterados após 8161b5b tiveram Git blob verificado. A referência alpha.3, o checkpoint a011304 e o painel oficial não estavam no remoto consultado. 15/15 estruturais e 16/16 de estabilidade são status locais informados; FIRMITAS anterior registrou 15/16 e p99 260,82 ms vs limite de 250 ms. Sem o artefato mais recente não alteramos escopo ou denominadores.

Reteste físico do Core público em Linux: **59 aprovados e 3 ignorados** com seleção de testes de Trajectory Predictor, Oracle/Ledger e ponte; MCP opcional indisponível no ambiente da suíte. Isso não é teste da instalação compartilhada. A transferência REMOTE LAB teve o SHA externo e 33 hashes internos conferidos, com relatório de bancada somente lido. A distribuição Codex Local MCP 2.4.0 está documentada; conexão, run remoto e estado instalado não foram sondados. Logs locais de STABILITAS descrevem falso disponível para Claude/OpenCode na 0.6.1 e a separação entre validar a ponte e validar workers.

A matriz valida a origem de cada afirmação. Onde o painel oficial não foi recuperado, os gates de investigação são sugestões verificáveis para consultar e reconciliar com o painel, sem mudar o produto. [Fontes](SOURCES.md) · [Matriz](ROADMAP_VALIDATION_MATRIX.md)

A reconstrução de 89f3b4f conferiu 119/119 blobs de src/tests. O Resource Governor foi testado independentemente no commit 1d170c5b: 8 aprovados e um skip Windows-only. Isso comprova o recorte Linux de uma branch separada. O binário Codex disponível mostrou 0.172.0-alpha.2; Claude Code, AGY, OpenCode, Gemini CLI e PowerShell não estavam no PATH consultado. Não confundir o binário Codex presente com sessão autenticada ou homologação de qualquer adaptador.

GV-04 exercitou APIs reais do Core público em oito fixtures de ativação. Nenhuma alteração operacional, privada ou nas branches de produto.

## Atualização CP-004

VA-05 confirma relevância de commit em lote sob saturação; PR-03 comprova diferença Linux CLI/API. Gate alpha.3 e homologação de canal permanecem pendentes. [Resultados e limites](CP004_RESULTS.md)
