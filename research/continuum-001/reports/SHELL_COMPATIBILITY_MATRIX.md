# Matriz de compatibilidade de shell e terminal

| Item | Categoria | Verificação sob o mesmo token, perfil e política |
|---|---|---|
| Windows PowerShell 5.1 | Shell | Caminho resolvido, versão, UTF‑8 no IPC e processo filho |
| PowerShell 7 MSI | Shell | Mesmo probe, mesma versão do MSIX quando disponível |
| PowerShell 7 Store/MSIX | Shell empacotado | Origem do binário resolvido, erro nativo de criação e repetibilidade |
| Windows Terminal Store | Host de terminal | Separar seleção do shell e prova via terminal; comparar com execução sem host |
| CMD | Shell | Unicode, passagem de argumentos e código de saída |
| Git Bash | Shell | Conversão de caminhos, descendentes e sinais |
| WSL | Fronteira de execução | Identidade do backend e cobertura de contenção; bloquear fallback automático entre domínios |
| ConPTY | Interface de pseudoconsole | Comparar fluxo UTF‑8, EOF e encerramento sob o mesmo shell |
| App Execution Aliases e PATH | Resolução | Resolução explícita, procedência do candidato e mudanças de política |

Todos os resultados nativos estão pendentes. Inventariar candidatos; normalizar a origem do executável; executar fixture inofensiva e temporizada com perfil real de sandbox; associar evidência a versões/canais; validar novamente após mudança. Somente selecionar alternativa previamente autorizada cujo probe passou com contenção equivalente. Estado obrigatório desconhecido bloqueia admissão. Opções de terminal e alias documentadas pela Microsoft. [ConPTY](https://learn.microsoft.com/en-us/windows/console/pseudoconsoles) · [Windows Terminal](https://learn.microsoft.com/en-us/windows/terminal/command-line-arguments)
