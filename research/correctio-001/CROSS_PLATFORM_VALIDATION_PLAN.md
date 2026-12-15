# Plano de validação multiplataforma

Toda evidência desta campanha é Linux x86_64. Simulação de plataforma não conta como execução real. Os protocolos abaixo rodam em máquinas reais, sem credenciais reais e sem tocar instalação operacional.

Preparação comum: `git archive 89f3b4f` (ou a alpha.3) + `git apply patches/*.patch`; venv limpo; registrar `ai_coordinator.__file__`, commit, SO, versão do Python, CPU e carga; 3 repetições; guardar brutos.

| Item | Windows 10/11 (NTFS) | macOS (APFS) |
|---|---|---|
| NEW-03 espelho | Antivírus ou indexador segurando `state.json` (violação de compartilhamento real); confirmar `msvcrt.locking` e novas tentativas | `flock`; espelho lento concorrente |
| DEF-03 árvore de processos | Job Object com `KILL_ON_JOB_CLOSE`; filhos `DETACHED_PROCESS` e `CREATE_BREAKAWAY_FROM_JOB` | `setsid` e duplo fork; macOS não tem subreaper: medir sobreviventes |
| DEF-16/17 | `def17_close_lab.py` com 4 leitores e 4 gravadores, 3/3 | Igual |
| NEW-02 | Lacuna de heartbeat com `regex`; wheel disponível offline | Igual, arm64 e x86_64 |
| NEW-04 lote | fsync no NTFS muda o custo; repetir a tabela de CP-003 | Igual |
| Startup ≤ 500 ms | Frio após reinício e com Defender ativo | Frio após reinício |
| MCP | Stub e, com aprovação, SDK `mcp` real | Igual |
| Credenciais | Credencial sintética no Credential Manager; worker como mesmo usuário (esperado: lê) e como conta separada ou AppContainer (esperado: não lê) | Keychain com item sintético; processo do mesmo usuário e com sandbox |
| Identidade | Portão de manifesto contra instalação editável, wheel e cópia adulterada | Igual |

Critério: cada linha passa nas 3 repetições sem flexibilizar limites oficiais. Resultado vai para HOMOLOGATION_MATRIX.md.
