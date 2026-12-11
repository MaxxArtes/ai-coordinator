# Matriz de capacidades e plataformas

Consultada em 11/12/2026. A documentação descreve interfaces disponíveis; a coluna de evidência identifica o que foi testado. Fixar versão, binário, plataforma, política e cobertura antes de ligar um adaptador real.

| Componente | Versão e plataforma | Descoberta, autorização e limites | Evidência e fonte |
|---|---|---|---|
| Codex CLI / App Server | 0.172.0-alpha.2 no Linux, Windows pendente | Sessões, eventos, approvals e interrupt documentados. Hooks de lifecycle variam por ferramenta e requerem confiança. Sandbox separado. | 331 esquemas gerados offline, nenhum turno real. [App Server](https://developers.openai.com/codex/app-server) · [Hooks](https://developers.openai.com/codex/hooks) |
| OpenCode | Documentação de CLI e plugins V1/V2. Versão nativa não aferida. | Inventariar plugins, eventos, MCP, subagentes e Code Mode. Aplicar política por ação. | Documental. [CLI](https://opencode.ai/docs/cli/) · [Permissões](https://opencode.ai/docs/permissions) · [Migração](https://opencode.ai/docs/build/plugins/migrate-v1) |
| Claude Code | Documentação atual. Binário não disponível. | Hooks de sessão, ferramenta e interrupção. Cobertura e timeout dependem de contexto. Frente especializada fará testes. | Documental. [Hooks](https://code.claude.com/docs/en/hooks) |
| MCP stdio | SDK Python 1.29.0 Linux. Projeto declara 2.x. | Descoberta e leitura tipadas. Identidade e escopo mantidos no servidor da fixture. Cobertura de caminhos nativos depende de outro mecanismo. | T07 real; cancelamento de protocolo pendente. [Transporte](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) · [Cancelamento](https://modelcontextprotocol.io/specification/2025-11-25/basic/utilities/cancellation) |
| Bash | 5.2.37 Linux | Probe fixo com UTF‑8 e código de saída. | Exercitado. [Status de saída](https://www.gnu.org/software/bash/manual/html_node/Exit-Status.html) |
| PowerShell | 5.1/MSI/MSIX. Binário ausente. | Resolver executável efetivo e canal; validar token, ConPTY e encoding com sandbox ativo. | Documental. [CONTINUUM CP-006](https://github.com/MaxxArtes/ai-coordinator/blob/ed73a51921c055991f2c477faf58fa0f83fcdf88/research/continuum-001/checkpoints/CP-006.md) |
| CLI pytest, npm, pip, Cargo, Git | Linux, Cargo ausente | Comandos fixos e captura separada dos streams. Não houve instalação. | Fumaça local para pytest, npm, pip e Git. |
| Executores local e remoto | Linux Cloud, Windows e remoto pendentes | Inventariar quotas, identidade, encerramento, reentrada e fencing por backend. | Cloud sem Landlock disponível. bwrap recusado pelo host. |
