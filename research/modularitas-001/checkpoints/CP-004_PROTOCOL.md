# CP-004 · Protocolo de continuidade (M11–M15)

Base CP-003 adfe36e4467ca3c2a213a9430f7762349e15db8d. Continuidade iniciada às 11:49 de Cuiabá (15:49 UTC) de 15/12/2026, após interrupção da sessão anterior por limite de uso. Nenhum dado anterior foi regerado ou substituído. Fontes: v0.5.1 (9346a0c), 0.6.1 (678e0f6), alpha.2 (89f3b4f). A candidata 0.7.0a3 não existe no remoto nem neste ambiente; nada aqui homologa a alpha.3.

- M11. Migração estrutural real. Criar tarefa e checkpoint na 0.5.1, fazer backup online, abrir na 0.6.1 e na alpha.2, voltar à 0.5.1 sobre o banco migrado, restaurar o backup. Seis repetições. Interromper por SIGKILL a primeira abertura pela 0.6.1 em 31 atrasos. Aceite: nenhum estado parcial, integridade ok, reexecução converge para a assinatura de referência. Medir se o produto recusa binário antigo após migração.
- M12. Independência. Grafo de imports AST e execuções reais em Python 3.11, 3.12 e 3.13 com mcp e cryptography bloqueados por import hook. Aceite: API e CLI operam sem mcp; entry point MCP falha com erro tratável, sem traceback.
- M13. Servidor MCP interno real da alpha.2 com o SDK 2.x presente no host, stdio, três projetos, duas sessões cada, e 2/4/8 sessões concorrentes com criação. Aceite: consulta sem alteração de estado, erro para tarefa ausente, IDs únicos e integridade.
- M14. Build e distribuição offline sem Python do sistema. Toolchain CPython relocável já presente no host (python-build-standalone 3.14.5, setuptools 80.10.2). Dois builds limpos e um benigno com mesma versão; pacote autocontido com lock de hash, movido de diretório e executado num namespace de montagem que oculta todos os Pythons do sistema. Controle zipapp.
- M15. Atualização, rollback e interrupção com releases reais 0.5.1, 0.6.1 e alpha.2 instaladas pelo protótipo de cutover. Gates: hash, RECORD, schema, smoke, troca atômica sob flock. SIGKILL em sete passos × 3. Leitores durante trocas repetidas e seis ativadores concorrentes.

Sem rede, sem registros de pacotes, sem credenciais, sem ponte UNIVERSALIS, sem agentes. Tudo em diretórios temporários.
