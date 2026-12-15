# Matriz de completude · Core First. Modular by Design. Interface Optional. Integration Anywhere.

Base pública 89f3b4f, [pyproject](https://github.com/MaxxArtes/ai-coordinator/blob/89f3b4f5108ad03862566e50d536d1db8af4aadc/pyproject.toml) e [matriz de suporte](https://github.com/MaxxArtes/ai-coordinator/blob/89f3b4f5108ad03862566e50d536d1db8af4aadc/docs/support-matrix.json). Estados documentais não são aprovação comercial ou integração física.

| Superfície | Estado no recorte | Critério técnico proposto / dependência |
|---|---|---|
| Core independente | Pacote Python documentado | Autorização e efeitos ficam no Core, sem Desktop; testar import, lifecycle, upgrade e rollback. |
| CLI | Entry point em pyproject | Testar stdout JSON, códigos de retorno e comandos com dependências opcionais ausentes. |
| API | API Python implementada | Contrato versionado e semântica de callbacks/dados desconhecidos preservada. |
| SDK Python | API utilizável; produto SDK separado não atestado | Exemplos, tipagem e integração em projeto limpo, mesma identidade do Core. |
| SDK JS/TS | OpenCode tem plugin TypeScript; SDK público independente não atestado | Tipo gerado por schema, autorização delegada ao Core. |
| pip/PyPI | Build Python configurado | Testar wheel/sdist assinados, dependências e canais versão por versão. Publicação atual não auditada. |
| npm | Plugin OpenCode empacotado, distribuição global não atestada | Separar pacote adaptador e contrato, validar instalação e remoção. |
| MCP local | stdio documentado como suportado | Testar paridade, operação e cancelamento; três testes opcionais ignorados nesta suíte. |
| MCP remoto | Ponte 2.4.0 independente documentada | Identidade do operador e gate local preservados; confirmar versão e run autorizado de workers. |
| Desktop | App/Tauri e componentes existem | Preservar app como cliente. Alterações de UI fora desta missão. |
| Web | Produto Web completo não atestado | Reaproveitar componentes React, tokens de design e visão de logs. Substituir adaptador Tauri/IPC por transporte autenticado, com paridade e capacidades. |
| Docker | Suporte não atestado no recorte | Determinar isolamento, armazenamento, atualização e operação sem privilégios antes de promover. |
| Integração direta | API e CLI instaláveis documentadas | Um projeto consumidor, erro versionado, efeito autorizado e diagnóstico reproduzível. |
| Instalação modular | Extra MCP documentado; plugins isoláveis | Validar Core, MCP, adaptador por perfil e coexistência e remoção independente. |
| Atualização/desinstalação | Cobertura integral não atestada | Migração atômica, backup, verificação de arquivos/estado residual, rollback ensaiado. |
| Configuração, documentação e portabilidade | Matriz de suporte e README públicos | Instalação limpa Windows/Linux/macOS, localidade, compatibilidade com paths, diagnóstico orientado à pessoa. |

A licença declarada no pyproject é PolyForm Noncommercial. Conversão em oferta comercial exige decisão do titular sobre distribuição e licença; este relatório não a decide. Não iniciar interface nesta etapa. Governança e autoridade devem ser comuns a todos os consumidores.

## Atualização CP-004

Core/CLI/API: PR-03 achou diferença de efeitos em fixture alpha.2. MCP: ligação verificada por fonte, transporte pendente. pip: roda atualização offline com dependências herdadas. npm, SDKs, Desktop, Web e Docker: exigir testes próprios conforme estado confirmado no checkout; nenhuma interface implementada. [Resultados e limites](CP004_RESULTS.md)

## Atualização CP-006

PR-04 Core/pip: wheel reproduzido em ambiente fixo, 54 entradas de RECORD conferidas. O controle de clean venv sem fonte de cryptography falhou sem instalação parcial. API/CLI, SDKs, ponte, Desktop, Web e Docker retêm os gates específicos de homologação. [Evidências](CP006_RESULTS.md)
