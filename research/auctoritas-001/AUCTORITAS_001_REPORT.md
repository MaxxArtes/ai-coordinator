# AUCTORITAS 001 · relatório

Tarefa DUET-004 da fila `coordination/duet`. Início autorizado pelo Maxx no Claude Duet em 2026-12-16 13:29Z (sequência DUET-002 a DUET-009). Executor: claude-duet.

## Base, evidências e lacuna

- Base real: `feature/core-evolution-001` @ `89f3b4f` (0.7.0-alpha.2). Ramos lidos também: `desktop/v0.6.1-alpha.53`, `feature/desktop-governor-authority-574a8d7`, `feature/desktop-alpha54-governor`, `main` e pesquisas anteriores.
- **Lacuna:** nenhum ramo contém código ou documento do "MCP RC4". A palavra RC4 não aparece no repositório; o bloqueio de autoridade de sessões externas citado na missão não pode ser reproduzido nem lido aqui. Nada foi contornado ou testado contra ele.
- Evidência real disponível (alpha.2, Windows 11, Claude Code 2.1.322, medida por outra sessão e registrada no repositório): `docs/core-evolution-001/CLAUDE_CODE_ADAPTER.md`, `SECURITY_AUDIT.md`, `INTEGRATION_GATE.md`, `evidence/alpha2/claude_coverage_probe.json` e `claude_hook_failure_probe.json`, `scripts/integratio/claude_tool_observer.py` e `src/ai_coordinator/bridge.py`.
- **Medição física** (este container Linux, Python 3.13.18): corpus de decisões, ablação, controles negativos, fuzz com oráculo e custo por decisão, todos executando o protótipo. **Simulação:** o mundo (processos, contas, projetos) é modelado, não observado. **Homologação:** nenhuma.

## O que a alpha.2 já faz e o que falta (leitura do código)

| Ponto | alpha.2 | Achado |
|---|---|---|
| Quem emite sessão da ponte | `open_session` recusa só `AI_COORDINATOR_ROLE=worker`, uma variável que o próprio processo declara | **O emissor é observado (`opened_by_json`) mas não é verificado.** Um agente com terminal pode abrir sessão para si. Hoje isso só é evitado pela regra `deny` do `.claude/settings.json`, que é configuração do cliente |
| Operador humano | Não há identidade de operador na sessão | Sessão não diz quem autorizou |
| Conta do agente | Não registrada | Duas contas do mesmo tipo de agente são indistinguíveis |
| Projeto | Ligado à tarefa e à raiz do projeto; caminhos checados na origem | Bom |
| Executor | PID + horário de criação + `is_running`, época com fencing | Bom (G09 corrigido no gate) |
| Leitura nativa | Hook `PreToolUse` em modo mediado nega Read/Grep/Glob; com `onFailure: "block"` falha fechado | Terminal (`cat`, `Get-Content`) continua fora |
| Envio | A ponte é só leitura | Não há caminho de envio para aprovar |

## Modelo proposto (`proto/auth.py`)

Autoridade só existe depois de quatro homologações: **identidade** (operador autenticado, por exemplo com a sessão O5 da SESSIONIS 001), **projeto**, **conta** do agente e **sessão**. A emissão exige operador autenticado, cadeia de processos do emissor sem nenhum agente (`claude`, `codex`, `opencode`, também `.exe`) e sem processo indeterminado, e uma homologação registrada para a tupla (operador, projeto, conta, tipo de agente). Cada leitura confere sessão ativa, operador, projeto, conta, executor vinculado e vivo, ferramenta no escopo, caminho dentro do projeto, lista de arquivos sensíveis (`.env`, chaves, diretório privado), orçamento de linhas/bytes e de chamadas. Envio exige aprovação humana de uso único ligada ao digest de destino + conteúdo, à sessão e a um TTL de 5 min. Leituras nativas seguem o hook medido; leitura por terminal é marcada como **não coberta**, nunca como permitida ou negada. Qualquer requisição malformada, operação desconhecida ou erro interno nega.

## E1 · corpus (45 casos; `data/e1_corpus.csv`)

- 6 fluxos legítimos permitidos, 37 ataques negados, 2 lacunas declaradas (terminal = não coberto; hook que quebra sem `onFailure: "block"` = falha aberta, como medido na alpha.2). **0 divergências.**
- O corpus achou um erro no próprio protótipo: a primeira versão comparava a cadeia de processos com os tipos (`claude_code`) e não com os nomes de processo (`claude`), e deixou o agente abrir sessão para si. Corrigido antes do resultado final.

**Ablação:** cada checagem, desligada sozinha, libera pelo menos um ataque, exceto a de formato (os erros de formato também caem no "falha fechado"):

| Checagem desligada | Ataques que passam |
|---|---|
| operador autenticado | A1 |
| cadeia sem agente | A2 autoemissão, A3 cadeia indeterminada |
| homologação | A4–A7 conta, projeto, operador, tipo |
| sessão ativa | A15 expirada |
| identidade / conta | A11 / A12 |
| projeto | A13, A17 `../`, A18 caminho absoluto |
| executor | A9 outro executor, A10 executor morto |
| escopo da ferramenta / orçamento | A22 / A23 |
| leitura mínima | A19 `.env`, A20 diretório privado, A21 excesso de linhas |
| aprovação de envio | A24–A30 (sem aprovação, reuso, outro conteúdo, outro destino, vencida, outra sessão, recusada) |
| mediação nativa | A31, A32, A35 modo desconhecido |
| hook falha fechado | A33 crash, A34 timeout |

Revogação de sessão e de operador (A14, A16) e sessão externa não emitida (A8) são negadas por duas checagens independentes, por isso nenhuma ablação isolada as libera.

**Controles negativos:** "permite tudo" libera os 37 ataques. Uma aproximação das regras de emissão da alpha.2 (só a variável `worker`, sem operador, conta ou homologação, sem lista de arquivos sensíveis, sem envio) libera 10: autoemissão (A2, A3), emissão sem operador autenticado (A1), as quatro faltas de homologação (A4–A7), operador e conta trocados (A11, A12) e `.env` (A19). É uma aproximação feita a partir da leitura do código, não uma execução da alpha.2.

## E2 · fuzz com oráculo independente (`data/e2_fuzz.json`)

5 sementes × 4.000 requisições mutadas (campos trocados, removidos, tipos errados, sessão revogada em 20%). Um oráculo escrito separadamente confere cada "permitido". **0 violações em 20.000 requisições; 0 erros internos.** Para mostrar que o oráculo tem poder, a mesma semente com uma checagem desligada gera de 36 a 289 violações detectadas (orçamento: 0, porque o fuzz não esgota 200 chamadas; coberto pelo A23).

## E3 · custo (físico, 20.000 decisões × 3)

Leitura permitida 3,3–3,6 µs · negada 2,5–3,0 µs · aprovar e enviar 10–13 µs · decisão de ferramenta nativa 0,7–0,8 µs. Desprezível.

## Plano de diagnóstico local do RC4 (para o Maxx, sem contornar nada)

Tudo só leitura, no PC dele, com o Maxx executando ou acompanhando:

1. Identificar a versão instalada (`ai-coordinator --version`, versão do Claude Code) e de onde veio o RC4 (ramo, pacote ou artefato local).
2. Reproduzir o bloqueio uma vez e copiar a mensagem exata e o código de erro, sem tentar outro caminho.
3. Listar a configuração ativa: `.claude/settings.json` do projeto e do usuário (hooks, `onFailure`, regras `deny`), `.mcp.json`, e as variáveis `AI_COORDINATOR_*` presentes no ambiente do `claude` (nomes, não valores).
4. Ver no SQLite do Coordinator a linha da sessão (`bridge_sessions`: estado, `expected_executor`, `opened_by_json`, época, expiração), sem copiar segredos.
5. Conferir se o bloqueio vem do Coordinator (código `BridgeError`), do hook (`permissionDecision: deny`) ou do Claude Code (permissões), e anotar qual.
6. Com isso, decidir: bloqueio correto (manter), regra de emissão que falta (homologação) ou falha de vínculo (executor, época). Qualquer mudança passa por PR com testes, nunca por desativar o bloqueio.

## Recomendação

1. Tornar a emissão de sessão uma decisão do servidor: recusar quando a cadeia do emissor tem agente ou processo indeterminado, independentemente da configuração do cliente.
2. Acrescentar operador e conta à sessão e exigir homologação da tupla (operador, projeto, conta, tipo), registrada pelo operador autenticado.
3. Somar a lista de arquivos sensíveis à leitura da ponte.
4. Quando houver envio, exigir aprovação de uso único ligada ao digest.
5. Manter terminal declarado como não coberto até haver isolamento do SO.

## Limitações

- Sem código RC4: o bloqueio real não foi visto, e este trabalho não afirma nada sobre ele.
- Processos, contas e cadeias são modelados; a observação real pelo SO só foi medida na alpha.2 em Windows por outra sessão.
- Nada validado em alpha.3, Windows ou macOS nesta missão. Sem agentes reais, credenciais ou APIs pagas.
