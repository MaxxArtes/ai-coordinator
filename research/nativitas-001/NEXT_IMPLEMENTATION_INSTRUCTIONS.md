# NATIVITAS 001 · próximas instruções

Nada aplicado ao produto. Requer autorização do Maxx.

1. Levar `hookd` para o Core como módulo experimental atrás de flag desligada por padrão; mesmas tabelas do observador e teste de equivalência (`tests/test_nativitas.py::test_same_decisions_as_real_observer`).
2. Cliente nativo no workspace do Tauri (Rust), com falha fechada (saída 2) e timeout.
3. Desktop inicia e supervisiona o serviço com `CREATE_NO_WINDOW`; canal named pipe/AF_UNIX com ACL do usuário; época a cada início.
4. Git: `sync` por padrão; `stat_cache` só depois de repetir o E2 no Windows (NTFS) sem nenhum erro.
5. Medir no PC do Maxx, com ele: S0 vs cliente nativo, antivírus ligado, 200 chamadas.
6. Opção liga/desliga no Desktop que troca a linha do hook; rollback = voltar ao `claude_tool_observer.py`.
