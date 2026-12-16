# NATIVITAS 001 · relatório

Tarefa DUET-005 da fila `coordination/duet`. Início autorizado pelo Maxx no Claude Duet em 2026-12-16 13:29Z (sequência DUET-002 a DUET-009). Executor: claude-duet.

## Base e escopo

- Base real: `feature/core-evolution-001` @ `89f3b4f` (0.7.0-alpha.2). O hook atual é `scripts/integratio/claude_tool_observer.py`: o Claude Code cria um processo Python a cada chamada de ferramenta (`PreToolUse`, `matcher: "*"`), que importa módulos, decide, grava log e sai. O Desktop (`desktop/src-tauri/src/main.rs`) e o Core (`process.py`, `runtime.py`, `fs_sandbox.py`) já usam `CREATE_NO_WINDOW` nos processos que eles mesmos criam.
- Tudo em `research/nativitas-001/`. Nada em `src/`, `main`, runtime, MCP, agendamentos, hooks reais ou percentuais oficiais. Nenhuma dependência baixada: só a biblioteca padrão e o `gcc` já presente no container.
- **Medição física:** container Linux x86_64, Python 3.13.18, git local. **Simulação:** nenhuma (todas as cargas são execuções reais de processos). **Homologação:** nenhuma; **nada foi executado em Windows**, e o Claude Code real não foi chamado (o hook é invocado do mesmo jeito que o Claude Code o invoca: processo novo, JSON no stdin, código de saída 2 bloqueia).

## Protótipo

- `proto/hookd.py`: serviço persistente num socket Unix com permissão só do usuário (umask 077). Mesmas tabelas e mesma resposta `deny` do observador real; controle Git síncrono (calcula enquanto o cliente espera); débito de cota atômico em SQLite (`BEGIN IMMEDIATE` + `UPDATE … RETURNING`); época incrementada a cada início.
- Clientes: `proto/hook_client.py` (Python `-I -S`) e `proto/hook_client.c` (nativo, ~40 linhas). Qualquer falha, timeout de 5 s ou erro do serviço sai com código 2: no Claude Code isso **bloqueia** a ferramenta (falha fechado).
- Estratégias de Git: `sync` (roda `git rev-parse` + `git status` a cada chamada), `index_cache` (reusa enquanto HEAD e index não mudam) e `stat_cache` (reusa só se nenhum arquivo do projeto, HEAD, index ou ref mudou em mtime em ns ou tamanho).

## E1 · custo por chamada (200 chamadas por variante, `data/e1_bench.json`)

Mediana em ms (p95), projeto com 200 / 2.000 arquivos:

| Variante | Processos por chamada | 200 arquivos | 2.000 arquivos |
|---|---|---|---|
| Piso: criar `/bin/true` | 1 | 1,05 (1,5) | 1,10 (1,9) |
| S0 hook atual em subprocesso | 1 | 26,2 (36,5) | 30,0 (40,9) |
| S1 hook atual + Git síncrono | 3 | 64,6 (82,3) | 73,3 (86,4) |
| Serviço + cliente Python | 1 | 22,5 (31,7) | 23,4 (30,4) |
| Serviço + Git `sync` + cliente Python | 3 | 52,3 (64,5) | 54,7 (66,5) |
| Serviço + Git `stat_cache` + cliente Python | 1,01 | 25,0 (52,7) | 30,8 (36,3) |
| **Serviço + cliente nativo** | 1 | **1,70 (2,06)** | **1,80 (2,21)** |
| **Serviço + Git `stat_cache` + cliente nativo** | 1,01 | **2,53 (3,48)** | **6,28 (8,71)** |

- O custo do hook atual é quase todo a partida do Python (~9 ms só para iniciar `-I -S`, mais imports). Um serviço persistente com cliente em Python economiza só 13–22%.
- Com cliente nativo, a decisão cai de 26–30 ms para 1,7–1,8 ms (**−93% a −94%**), praticamente o custo de criar um processo. Com controle Git, de 65–73 ms e 3 processos para 2,5–6,3 ms e ~1 processo (**−91% a −96%**).
- Todas as 200 respostas de cada variante foram idênticas às do observador real (código de saída e JSON). Memória do serviço: 14,6–15,2 MB.
- O custo do `stat_cache` cresce com o número de arquivos (varredura de mtime): 0,7 ms com 200 e 4,1 ms com 2.000 dentro do processo. Para projetos muito maiores, o próximo passo seria um observador de sistema de arquivos, não testado.

## E2 · o controle Git continua síncrono? (`data/e2_git_race.json`)

3 sementes × 300 alterações aleatórias (editar com mesmo tamanho, editar, criar não rastreado, `add`, `commit`, voltar a limpo, trocar de branch, apagar, só `touch`), cada uma seguida de uma consulta imediata, comparada com `git` executado logo depois:

| Estratégia | Respostas erradas | Processos Git por consulta |
|---|---|---|
| `sync` | 0 / 900 | 2,0 |
| `index_cache` | **51 / 900** (edição, edição com mesmo tamanho, arquivo novo, exclusão) | 1,7–1,8 |
| `stat_cache` | 0 / 900 | 2,0 quando algo mudou; 0,01 sem mudança (E1) |

Usar só HEAD e index como chave é **inseguro**: o hook diria "limpo" com o diretório sujo. `stat_cache` acertou tudo e só evita o Git quando nada mudou.

## E3 · cota, queda do serviço e memória (`data/e3_robust.json`)

- **Cota sem falhas:** 6 clientes em paralelo × 100 chamadas, cota 300: exatamente 300 permitidas e 300 negadas.
- **`kill -9` no meio**, reinício 0,2 s depois: 299 permitidas, 69 negadas por cota, 232 bloqueadas enquanto o serviço estava fora. O banco registra 300: um débito foi gravado e a resposta se perdeu com a queda, e o cliente bloqueou. **Nunca passou da cota.** Época 1 → 2.
- **Serviço desligado:** 50 de 50 chamadas bloqueadas (código 2), nenhuma liberada.
- **Memória:** 16,1 MB em 0, 1.000, …, 5.000 chamadas, sem crescimento; 2 threads ao final.

## Plano Windows (não validado)

1. **Serviço** iniciado pelo Desktop, que já cria processos com `CREATE_NO_WINDOW`, ou com `pythonw.exe`. O serviço cria `git` com `creationflags=CREATE_NO_WINDOW`, como o `runtime.py` já faz.
2. **Canal:** named pipe com ACL só para o SID do usuário (ou `AF_UNIX`, disponível no Windows 10 1803+ e 11, com ACL no arquivo). Recusar conexão de outro usuário.
3. **Cliente nativo** pequeno (por exemplo em Rust no workspace do Tauri, que já existe), sem janela. Hipótese a medir: um executável com subsistema Windows ainda lê o stdin herdado do Claude Code. Se não ler, usar subsistema console; quem decide se aparece janela é o processo pai (o Claude Code).
4. **Medir no PC do Maxx** (com ele): S0 vs cliente nativo, com o antivírus ligado. No Windows a criação de processo costuma ser mais cara, então o ganho pode ser maior, mas isso **não foi medido**.
5. **mtime no NTFS** tem resolução de 100 ns: repetir o E2 lá antes de confiar no `stat_cache`; se houver dúvida, usar `sync`.
6. Hook com `onFailure: "block"` e `timeout`, como já exige a alpha.2.

## Rollback

O hook é uma linha no `.claude/settings.json`. Voltar é trocar o comando do cliente de volta para `python … claude_tool_observer.py`, que continua no repositório sem mudanças. Atenção: com o cliente novo e o serviço parado, **toda** ferramenta fica bloqueada (falha fechado). Por isso a troca precisa ser uma opção explícita no Desktop (liga/desliga), e o Desktop deve reiniciar o serviço sozinho antes de mostrar o erro.

## Recomendação

Serviço persistente + **cliente nativo** + Git `stat_cache` (ou `sync` onde o `stat_cache` não for validado), com cota atômica e falha fechada. Cliente em Python não compensa. Tudo atrás de flag desligada por padrão, medido no Windows antes de ligar.

## Limitações

- Sem Windows, sem macOS, sem alpha.3, sem Claude Code real nesta missão.
- Varredura de mtime não testada acima de 2.000 arquivos nem com submódulos.
- Fora do escopo: custo de log em disco lento e várias sessões do Claude Code dividindo o mesmo serviço (o teste de cota usou 6 clientes paralelos, não sessões reais).
