# Plano de implementação

Ordem por risco e simplicidade. Cada passo leva o patch, seus testes e a mutação correspondente; a suíte completa deve ficar igual à base.

1. DEF-16/17 guarda da conexão (`def16_17_guarded_connection.patch`). Primeiro, porque elimina queda do interpretador e leituras erradas que contaminam outras medições.
2. NEW-01 ledger (`new01_atomic_quota.patch`) mais uma ferramenta de quarentena para ledgers que já tenham duplicata.
3. NEW-03 espelho pós-commit (`new03_storage_mirror.patch`).
4. MCP trava de inicialização (`mcp_runtime_init_lock.patch`).
5. DEF-03 espera de grupo (`def03_process_group_wait.patch`); contenção por subreaper (Linux) e Job Object (Windows) como trabalho separado.
6. NEW-02 motor `regex` com prazo, depois de aprovar a dependência e incluir o wheel offline.
7. Portão de identidade: manifesto de payload assinado fora do wheel, verificado antes de expor capacidades com efeito.
8. Campo de época de schema persistido, para habilitar a regra de leitor somente-leitura.
9. Decisões de produto: DEF-06 (sessão atravessa checkpoint?) e DEF-14 (cobrar e registrar na mesma transação).
10. Com a alpha.3: reproduzir NEW-04, NEW-05 e integrações, rodar os arneses desta pesquisa e só então reclassificar.
