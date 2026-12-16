# SESSIONIS 001 · relatório

Tarefa DUET-003 da fila `coordination/duet`. Início autorizado pelo Maxx no Claude Duet em 2026-12-16 13:29Z (sequência DUET-002 a DUET-009). Executor: claude-duet (sessão única).

## Base e escopo

- Base real: `feature/core-evolution-001` @ `89f3b4f` (v0.6.1 alpha.2). alpha.3 não está no remoto.
- **Lacuna:** o código do MCP RC4 e do fluxo de TOTP não está em nenhum ramo do repositório (busca em `main` e na alpha.2 por `totp`/`rc4`: nada). O que existe e foi lido: `desktop/auth/authorizer.py` (sessões de IPC do desktop) e `src/ai_coordinator/bridge.py` (sessão do bridge MCP com TTL, época e orçamento). Por isso esta missão compara **desenhos** num protótipo isolado; não descreve nem testa o RC4 real.
- Tudo em `research/sessionis-001/`. Nada em `src/`, `main`, runtime, MCP, agendamentos ou percentuais oficiais. Nenhum TOTP ou identificador real foi criado, guardado ou registrado: os segredos dos testes são gerados na hora e somem com o processo.
- **Medição física** (container Linux, Python 3.13.18): corpus de ataques executado contra o protótipo (E1), custo por validação (E3). **Simulação** (relógio virtual): continuidade entre mensagens (E2, E2b). **Homologação**: nenhuma.

## O que o código atual faz (leitura, alpha.2)

- `DesktopAuthorizer` guarda tokens de sessão em claro num dicionário em memória, **sem TTL absoluto nem ocioso**, sem vínculo à instância do cliente, revogação só por token, e o token carrega o nome do perfil (`dtsess_<perfil>_…`). A comparação é em tempo constante.
- O bridge MCP já tem o que falta ali: TTL, época com fencing (nova época revoga a capacidade anterior) e orçamento atômico. Ele é a base natural para a continuidade de sessão.

## Opções comparadas (`proto/sess.py`)

| | Descrição |
|---|---|
| O1 | TOTP em cada chamada de execução (leituras sem autenticação neste modelo) |
| O2 | Identificador portador sem vínculo, que o cliente relê da própria conversa (modo ingênuo) |
| O3 | Token assinado com TTL, sem estado no servidor |
| O4 | Identificador opaco; servidor guarda só o SHA-256; vínculo a operador + instância do cliente; TTL absoluto 8 h e ocioso 20 min; revogação por sessão e por operador; rotação a cada 30 min sem janela de tolerância |
| O5 | O4 + prova de posse por requisição (HMAC da chave da sessão sobre contador‖ferramenta‖digest dos argumentos, contador estritamente crescente) |

Em todas, `execute`/`release` exigem aprovação de passo-a-mais: o operador confirma um TOTP no servidor, que emite uma aprovação de uso único ligada ao digest da ação, ao escopo e à sessão, com TTL de 5 min. O mesmo código TOTP não vale duas vezes no mesmo passo de 30 s; 5 erros bloqueiam por 5 min. Os identificadores ficam no processo do cliente (variável de ambiente/cofre do sistema), nunca na conversa; o log passa por um redator.

## E1 · corpus (execução real, 5 sementes; `data/e1_attacks.csv`)

Fluxos legítimos (esperado 5/5):

| Caso | O1 | O2 | O3 | O4 | O5 |
|---|---|---|---|---|---|
| leitura | 5 | 5 | 5 | 5 | 5 |
| execução com aprovação | 5 | 5 | 5 | 5 | 5 |
| continua depois de a conversa perder o contexto | 5 | **0** | 5 | 5 | 5 |
| 7 h de uso com rotação | 5 | 5 | 5 | 5 | 5 |

Ataques (esperado 0/5):

| Ataque | O1 | O2 | O3 | O4 | O5 |
|---|---|---|---|---|---|
| identificador tirado da conversa ou do log, usado em outro cliente | 0 | **5** | 0 | 0 | 0 |
| identificador roubado do processo, usado em outro cliente | 0 | **5** | 0 | 0 | 0 |
| reenvio da mesma requisição | 0 | **5** | **5** | **5** | 0 |
| reuso de aprovação / outra ação / execute→release / depois do TTL | 0 | 0 | 0 | 0 | 0 |
| reuso do mesmo código TOTP | 0 | 0 | 0 | 0 | 0 |
| força bruta de 1.000 tentativas (só 20 avaliadas pelo bloqueio) | 0 | 0 | 0 | 0 | 0 |
| uso depois de 25 min parado | 0 | **5** | **5** | 0 | 0 |
| uso depois de 9 h | 0 | **5** | 0 | 0 | 0 |
| depois de revogar a sessão / o operador | 0 | **5 / 5** | **5 / 5** | 0 | 0 |
| identificador antigo depois da rotação | 0 | **5** | **5** | 0 | 0 |
| execução sem aprovação | 0 | 0 | 0 | 0 | 0 |
| vazamento do armazenamento de sessões dá acesso | 0 | **5** | **5** | 0 | 0 |
| segredo no log / na conversa | 0 | **5 / 5** | 0 | 0 | 0 |

Só O5 fechou todos. O4 fecha tudo menos o **reenvio** de uma requisição capturada dentro da validade (leituras; execuções continuam protegidas pela aprovação de uso único). O3 não revoga antes do vencimento e um vazamento da chave de assinatura forja qualquer sessão. O2 falha em quase tudo. O vazamento do segredo TOTP do servidor compromete todas as opções igualmente; ele precisa ficar no cofre do sistema, separado do armazenamento de sessões.

## E2 · continuidade com perda de contexto (simulação com o protótipo; 100 sessões × 60 mensagens; `data/e2_summary.csv`)

Pedidos de TOTP ao humano por 100 mensagens (10 delas são execuções, que sempre pedem aprovação):

| Opção | perda de contexto 0% | 10% | 30% | recusas indevidas por sessão | identificador exposto na conversa |
|---|---|---|---|---|---|
| O1 | 10,7 | 10,2 | 9,6 | 0 | 0 |
| O2 | 13,2 | 22,3 | **43,2** | 0 | 1,5 → 20,2 |
| O3 | 14,8 | 14,5 | 13,8 | 0,9 | 0 |
| O4 / O5 (ocioso 20 min) | 27,5 | 27,9 | 26,5 | 7,8–8,3 | 0 |

- Guardar o identificador fora da conversa torna a continuidade **independente da perda de contexto** (O3–O5 ficam iguais de 0% a 30%). Guardá-lo na conversa (O2) multiplica pedidos e exposições.
- O1 parece barato porque neste modelo as leituras não são autenticadas; com TOTP também nas leituras seriam 100 pedidos por 100 mensagens.
- O custo de O4/O5 vinha do TTL ocioso de 20 min, que expira em toda pausa longa. Varredura para O5 (`data/e2b_ttl_summary.csv`, perda de contexto 10%):

| Ocioso | absoluto 8 h | absoluto 12 h |
|---|---|---|
| 20 min | 27,9 pedidos · 8,3 recusas | 27,9 · 8,3 |
| 60 min | 20,2 · 4,0 | 20,2 · 4,0 |
| 120 min | 14,5 · 0,9 | **13,8 · 0,5** |
| 240 min | 14,5 · 0,9 | 13,8 · 0,5 |

Com ocioso de 120 min e absoluto de 12 h, O5 pede só ~3,8 TOTPs de login por 100 mensagens além das aprovações obrigatórias. Como em O5 o identificador sozinho não serve (precisa da chave de posse e do vínculo), um ocioso mais longo custa menos risco do que em O2/O3. Esperas por código já usado no mesmo passo de 30 s: 0,2–0,9 por sessão.

## E3 · custo por validação (físico, 20.000 chamadas × 3; `data/e3_latency.txt`)

O1 0,13–0,16 µs (leitura sem checagem) · O2 0,15–0,26 µs · O4 1,05–1,08 µs · O3 4,6–5,0 µs · O5 6,3–7,9 µs. Desprezível perto de qualquer chamada de ferramenta.

## Recomendação

O5 com TTL ocioso de 120 min e absoluto de 12 h, rotação a cada 30 min feita pelo cliente sem intervenção, identificador e chave guardados no processo/cofre do sistema (nunca na conversa, no GitHub, na memória textual ou em log), aprovação TOTP de uso único por ação para execução e liberação, bloqueio após 5 erros, e o segredo TOTP no cofre separado. Reaproveitar a época/fencing do bridge para que uma nova sessão revogue a anterior.

## Limitações

- O RC4 e o fluxo TOTP reais não estão no repositório; nada aqui foi testado contra eles.
- Transporte (stdio/HTTP), roubo de memória do processo e comprometimento do próprio host estão fora do modelo: com o host comprometido, nenhuma das opções protege.
- E2 é simulação: padrão de uso e pausas são suposições, não medidas do Maxx.
- Nenhum token de modelo medido.
