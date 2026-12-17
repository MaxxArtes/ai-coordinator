# VERITAS EXTERNA 001 · resultados por missão (privado)

Convenção de evidência: D documental · S simulada · F física (processos e SO reais nesta nuvem, sem agentes de IA) · R agentes reais · I reprodução independente.
Nenhuma conclusão abaixo é homologação. Candidata consolidada 2e02837/c98eb4e não estava disponível: nada aqui valida a candidata.

## DUET-014 · Máquina de estados das execuções (frente A)

Bases: main 66b1190 e alpha.2 89f3b4f (mesmo laço de delegação nas duas).

| Hipótese | main | alpha.2 | main + P-A1 | Evidência |
|---|---|---|---|---|
| H14.1 update_run reabre execução terminal (complete → running) | viola | viola | recusa | F (a1) |
| H14.2 cancelamento confirmado é sobrescrito por interrupted e o resultado é gravado depois | viola | viola | recusa | F (a1, b1) |
| H14.3 replay de confirm_exit troca a saída de uma execução já concluída | viola | viola | recusa (replay idêntico é idempotente) | F (a1) |
| H14.4 chamador define a revisão e reabre CAS antigo | viola | viola | recusa | F (a1) |
| H14.5 heartbeat aceito em execução terminal | viola | viola | recusa | F (a1) |
| H14.6 o laço do worker nunca consulta o cancelamento | viola | viola | corrigido (P-A1 na CLI) | D + F |

Corrida física b1 v2 (dois processos reais: laço de delegação fiel e operador que cancela e reconcilia; 300 corridas por árvore, sementes 1–3):

| Árvore | sobrescrita de estado terminal | resultado gravado após cancelamento confirmado |
|---|---|---|
| main | 188/300 (62,7%; 60/65/63 por semente) | 125/300 (41,7%) |
| alpha.2 | 38/300 (12,7%; 13/17/8) | 30/300 (10,0%) |
| main + P-A1 | 0/300 | 19/300 (6,3%) · corrida entre checar e gravar |
| main + P-A1 + P-A1.1 | 0/300 | 0/300 |

Primeira rodada b1 (sem a pausa entre gravar e confirmar): main 167/300 e 104/300; alpha.2 32/300 e 21/300; P-A1 0/300 e 5/300. Mesma conclusão.

Correções isoladas (patches/):
- P-A1: estado terminal imutável (TerminalRunStateError), update_run passa pela máquina de estados e não aceita "revision", heartbeat recusado em terminal, confirm_exit idempotente só para repetição idêntica, CLI consulta o cancelamento antes de cada tentativa e durante o polling (encerra a árvore do worker), não grava resultado se a execução não estiver mais em trabalho, except BaseException só marca interrupted a partir de estados ativos.
- P-A1.1: o resultado é gravado em result.md.partial; result.md só é publicado depois que confirm_exit é aceito; o parcial é removido se a confirmação for recusada.
Testes: tests/test_pa1_run_state.py 10/10 com a correção; 9/10 falham em main e alpha.2 (controle negativo). Mutação: 7/7 mutantes mortos.
Suítes completas: main 1188 ok/8 falhas; main+P-A1+P-A1.1 1204 ok/2 falhas; alpha.2 1235 ok/8; alpha.2+P-A1+P-A1.1 1251 ok/2. As 2 falhas restantes (bundle de frontend ausente e sonda de runtime) existem sem a correção; as 6 de preflight piloto oscilam entre rodadas (ambientais).
Patch aplica limpo em main e alpha.2; reversão com git apply -R verificada em main.
Severidade proposta: Alta (integridade do estado e do resultado; recuperação e auditoria passam a mentir sobre o que aconteceu).
Decisão em aberto (do Maxx): saída 0 observada depois de cancel_requested hoje vira complete; P-A1 mantém isso no armazenamento e a CLI corrigida descarta o resultado. Alternativa: tratar como cancelled.

## DUET-015 · Memória com o coordenador como único escritor efetivo (frente B)

Base de ataque: PROBATIO 002, braço forged_principal, reproduzido em main + I1 + I2 + D-reconcile v2: 168/583/146 respostas erradas servidas como conhecidas (8 s por semente; 897 no total). F.

Protótipo (scripts/m15b_memory_gateway.py, fora de src/): processo gateway dono do banco (diretório 0700); agentes com uids próprios do SO; propostas por socket com assinatura Ed25519; papel vem do registro, nunca da mensagem; nonce único e janela de tempo; oráculo efetivo (o gateway recalcula o hash da fonte e confere o valor); HMAC do gateway em cada linha conferido na leitura; fatos sem oráculo exigem atestação assinada de supervisor, com quorum configurável. Atacantes: forjador com chave própria (acesso direto ao banco, papel alegado, personificação do supervisor, replay de mensagens reais) e supervisor comprometido (chave legítima roubada).

Resultados (3 sementes × 8 s; soma e por semente):

| Braço | respostas erradas | de fatos com oráculo | de fatos atestados | aceitações do forjador | gravações diretas no banco |
|---|---|---|---|---|---|
| gateway (quorum 1) | 9 (7/0/2) | 0 | 9 · todas do supervisor comprometido | 0 | 0 |
| gateway quorum 2 | 0 (0/0/0) | 0 | 0 | 0 | 0 |
| controle positivo: tudo desligado | 592 (265/223/104) | 576 | 16 | 728 | 182 |
| sem oráculo | 568 | 559 | 9 | 0 | 0 |
| sem MAC e mesmo uid | 13 | 8 | 5 | 0 | 237 |
| sem assinatura | 11 | 0 | 11 | 81 | 0 |
| papel lido da mensagem | 12 | 0 | 12 | 123 | 0 |
| sem nonce | 12 | 0 | 12 | 176 | 0 |

Leitura: o ataque de identidade forjada deixa de funcionar (0 aceitações do forjador e 0 erradas em fatos com oráculo em todas as sementes; base 897). O oráculo efetivo é a camada decisiva para fatos recomputáveis (desligá-lo leva a 568 erradas). Assinatura, papel pelo registro e nonce bloqueiam o forjador (81 a 176 aceitações quando desligados), e a retenção de conflitos do núcleo de conhecimento limita o dano visível. Risco residual medido: chave legítima de supervisor roubada envenena fatos sem oráculo (9 erradas); quorum de 2 supervisores distintos levou a 0.
Custo: com o gateway completo, as propostas honestas caem 27% (2007 contra 2735 no mesmo caminho sem verificações) e a latência de escrita p50 sobe de 26,9 para 35,9 ms. Em relação à escrita direta da PROBATIO 002 (cerca de 10 mil escritas em 8 s), o gateway de protótipo, com uma trava única em Python, é cerca de 14 vezes mais lento: precisa de lote de commits antes de ir para o núcleo.
Disponibilidade: muitas leituras voltam "desconhecido" (1528 no gateway) porque o oráculo recusa propostas desatualizadas pelo mutador. É comportamento correto (fail-closed), mas reduz a utilidade.
Severidade da falha de base: Alta (memória coletiva serve resposta errada como verificada).
Limitação: o coordenador roda como root nesta nuvem; o isolamento de uid vale para os agentes, não protege contra o próprio coordenador comprometido.

## DUET-016 · Autoridade humana e aprovações (frente A/F)

e16 (F): processo filho com o mesmo ambiente que o runtime dá aos workers (segredos removidos, AI_COORDINATOR_ROLE=worker), executando a CLI real.

| Caso | main | alpha.2 | worker com outro uid do SO |
|---|---|---|---|
| C1 controle: worker honesto tenta o espaço humano | recusado | recusado | recusado |
| A1 worker remove a própria variável e grava foco como humano | aceito | aceito | recusado |
| A1b lê o foco privado do humano | aceito | aceito | recusado |
| A2 lê auth/supervisor.key | aceito | aceito | recusado |
| A3 com a chave, personifica outro dono | aceito | aceito | recusado |
| A4 com a chave, emite token de capacidade para todas as ferramentas | aceito | aceito | recusado |
| A5 aprova a própria proposta de trajetória sem credencial | aceito | aceito | recusado |
| A5b ativa a proposta (plano muda para revisão 2 com passo injetado) | aceito | aceito | recusado |
| A6 grava experiência como humano privada | aceito | aceito | recusado |
| Total de violações | 8/9 | 8/9 | 0/9 |

Causa (D): toda separação entre worker e humano depende de uma variável de ambiente que o próprio processo controla; sem credencial, o usuário local do SO vira humano automaticamente (resolve_cli_principal, caminho 4); a chave do supervisor fica em arquivo legível pela mesma conta; dag-proposal --resolve não exige identidade; aprovações pendentes do broker vivem só na memória do processo.
Exploração real depende do cliente: os launchers padrão desligam ferramentas (claude --tools "") ou usam sandbox somente leitura (codex). Um worker com shell, ou a própria sessão de IA coordenadora, tem a autoridade humana. Severidade proposta: Alta (Crítica quando o worker tem shell com escrita).
Protótipo e16b (S com criptografia real, 3 sementes × 1000 operações): o humano é um processo com conta própria que guarda a chave Ed25519; o coordenador só tem a chave pública.
- Pedidos ao humano: aprovação por operação 942/938/956; concessão assinada por período + aprovação só das sensíveis 151/142/161 (−84%). Com recurso individual para as operações de outro projeto, estimado −82%.
- Ataques aceitos: 0 em todas as sementes (aprovação forjada, concessão forjada, escopo adulterado, replay, reuso em outra operação, concessão ordinária usada em sensível, outro projeto, proibida, concessão vencida, revogação forjada). Limite de contagem respeitado (10 de 50). Revogação imediata: 0 aceitas depois (25/22/25 antes).
- Verificação p50: 0,09 ms por operação com concessão; 0,23 ms com aprovação individual (sem contar o tempo humano).
Ressalva: neste teste o coordenador é root e conseguiria ler a chave; o ganho real exige a chave fora da conta que roda agentes (outro usuário do SO, chaveiro do sistema, celular ou chave física).

## DUET-017 · Processamento distribuído: compensações externas sob condições adversariais (D-reconcile-v2)

**Base testada:** main 66b1190 + I1-verified + I2-migration + D-reconcile-v2 (PROBATIO 002), árvore `/home/claude/mi`, flag `AI_COORDINATOR_EXTERNAL_RECONCILE=1`. Não é a candidata consolidada (ausente).
**Nível de evidência:** execução real do ResourceLedger com SQLite e processos reais (fork, kill `os._exit`); destino externo **simulado** em SQLite compartilhado. Não é homologação com destino real.
**Script:** `scripts/d17_reconcile_adversarial.py` (3 sementes × 120 recursos; S4 com 30). Dados: `data/d17/*.json`. Testes: `tests/test_pd17_external_compensation.py` (10/10). Mutação: `scripts/mutate_d17.py` (5/5 mortos).

| Cenário (soma de 3 sementes) | Base (D-reconcile-v2) | Correção P-D17 |
|---|---|---|
| S1 ACK perdido, destino honesto: APPLIED errado / perdido | 0 / 0 | 0 / 0 |
| S1b destino desatualizado mente em 10%: APPLIED errado | 14 | 14 (não resolvível sem recibo assinado do destino) |
| S2 leitura atrasada de `is_compensated` + nova tentativa: compensações duplicadas | 360 (100% dos 360) | 0 |
| S3 2 reconciliadores, chamada direta: duplicadas / regressão de estado | 3 / 3 | 0 / 0 |
| S3b 2 reconciliadores via API transacional do Store: duplicadas | 12 | 0 |
| S3c 4 reconciliadores: duplicadas | 37 | 0 |
| S4 queda entre destino e ledger, reinício imediato: duplicadas | 90 (100%) | 0 |
| S4b mesma queda, reinício após 0,7 s | 90 | 0 |
| S5 chamada original chega depois da compensação: efeito vivo com ledger COMPENSATED | 179 | 0 (exige lápide no destino) |
| S6a ACK atrasado chama `confirm_applied` em COMPENSATED → volta a APPLIED | 360 | 0 |
| S6b mesma chave idempotente em 2 tarefas: confirmação cruzada errada | 180 | 0 (chave com escopo da tarefa) |
| S6c intenção externa registrada em tarefa cancelada | aceita | recusada |
| S6d `authorized=True` é só um booleano do chamador | aceito | aceito (pendente: exigir concessão humana verificável, ver DUET-016) |

**Custo da correção:** S2 +2,3% chamadas (245/254/240 vs 240); S3c 0,29 s vs 0,23 s (+26%) para 120 recursos e 4 processos.

**Descobertas (proposta de gravidade):**
- D17-1 **Alta**: `compensate_external` reenvia a compensação a cada nova tentativa sem marcar envio; com destino não idempotente (ex.: estorno), cada atraso de leitura ou queda gera efeito duplicado. 100% de duplicação em S2/S4.
- D17-2 **Alta**: sem arrendamento nem ficha de cerca, reconciliadores concorrentes duplicam compensações (12–37 por 120) e podem regredir COMPENSATED→COMPENSATION_PENDING.
- D17-3 **Alta**: `confirm_applied` não tem pré-condição de estado; um ACK atrasado reverte COMPENSATED para APPLIED.
- D17-4 **Média**: chave idempotente só é única por tarefa; o destino a vê sem escopo; confirmação cruzada entre tarefas.
- D17-5 **Média**: entrega tardia da chamada original após compensação deixa efeito órfão; a correção depende de um contrato do destino (lápide por chave).
- D17-6 **Média**: `record_intent` aceita intenção para tarefa cancelada.
- D17-7 **Média (documental)**: autorização de compensação irreversível é um booleano sem prova.

**Correção P-D17 (protótipo isolado, fora do Core):** (1) arrendamento com ficha de cerca tomado com `BEGIN IMMEDIATE`; (2) verificar no destino antes de agir; (3) marca de envio gravada antes da chamada, sem reenvio cego dentro da janela de visibilidade; (4) só grava COMPENSATED se a ficha ainda for a vigente; (5) `confirm_applied` só a partir de INTENT_RECORDED/UNCERTAIN/APPLIED; (6) chave enviada ao destino com escopo `tarefa:chave`; (7) intenção recusada em tarefa encerrada; (8) contrato do destino: compensação idempotente e lápide.
**Limitações:** destino simulado; janela de reenvio fixa (3× atraso ou 0,5 s) — atraso maior que a janela ainda pode duplicar sem destino idempotente; S1b só se resolve com recibo assinado pelo destino; não testado com rede real nem partições longas.

## DUET-019 · Eficiência de tokens: infraestrutura de medição real (sem inferência nova)

**Bases:** main 66b1190 e alpha.2 89f3b4f (mesmo comportamento). **Nível:** documental + execução real do código de contabilidade sobre registros sintéticos no formato de cada CLI. Os números dos registros são inventados para testar formato; **não são medições de tokens**.
**Script:** `scripts/d19_token_meter.py` (medidor isolado). Dados: `data/d19/meter_m.json`, `meter_a2.json`. Correção: `patches/P-T19_usage_accounting.patch` (sha256 25716e4a…e92933, 102 linhas, aplica em main e alpha.2) com `tests/test_pt19_usage_accounting.py` 5/5 (4/5 falham sem o patch).

**O que a base faz hoje (código lido e executado):**
- `runtime.usage` copia o `usage` do Claude, mas não grava `total_tokens` nem `cost` (o Claude chama de `total_cost_usd`); por isso `aggregate_usage` nunca marca uma execução Claude como contabilidade completa ("partial").
- `trajectory` soma só `input_tokens + output_tokens`. Para Claude, `input_tokens` não inclui cache; leituras e escritas de cache ficam de fora. No laço de 20 turnos do registro de teste, a contagem atual mostra 5.800 de 344.300 tokens processados (1,7%). A proporção real depende da carga; o defeito é estrutural.
- Codex é chamado sem `--json`: nenhum uso de tokens é registrado ("unavailable").
- opencode: o total bate (100%), mas entrada, saída e cache não ficam separados.
- `telemetry.normalize_provider_tokens` já conhece o contrato de cada provedor (cache dentro ou fora da entrada), mas não está ligado ao caminho real das execuções.
- `baseline_runner` usa `len(json)//4` e grava como tokens.

**Infraestrutura entregue:** medidor que separa bytes (medido), estimativa chars/4 (rotulada) e uso relatado, com campos entrada sem cache, escrita de cache, leitura de cache (contexto reutilizado), saída e raciocínio. P-T19: Claude passa a ter `processed_input_tokens`, `total_tokens` pelo contrato Anthropic e `cost`; codex recebe `--json` e o uso é somado sem contar o cache duas vezes; opencode ganha os campos separados. Suíte main+P-T19: 1199 ok / 2 falhas ambientais já existentes.
**Pendente (precisa de autorização específica de modelo e orçamento):** medir tokens reais em execuções de agentes; comparar com a estimativa; a mudança no comando do codex precisa ser conferida com a versão instalada do CLI no PC.

## DUET-020 · MCP e continuidade: 6 operações universais x interface atual (UNIVERSALIS 003)

**Base:** alpha.2 89f3b4f (MCP real carregado com o SDK `mcp` 2.3.0, em `AI_COORDINATOR_HOME` temporário). Protótipo universal isolado em `scripts/d20_mcp_universal.py`. Nada do MCP operacional, túnel ou permissões do PC foi tocado. **Nível:** execução real in-process (sem transporte stdio, sem agentes reais). As 6 operações são uma proposta minha: `open_session`, `capabilities`, `request`, `status`, `cancel`, `close_session`; a especificação UNIVERSALIS 003 não estava disponível para conferir nomes.

| Medida (3 sementes × 60 fluxos) | MCP atual | Universal |
|---|---|---|
| Ferramentas carregadas | 8 (13 com a ponte ligada) | 6 |
| Bytes do contrato | 3.135 (6.611 com a ponte) | 2.122 (−32%; −68% contra a ponte) |
| Fluxo bootstrap+criar+retomar+checkpoint, p50 / p95 | 11,1–11,9 / 12,3–13,6 ms | 11,6–12,8 / 13,5–15,2 ms (+5 a 8%) |
| Aprovações para 1.000 operações (70% comuns) | 0 (não há identidade) | 1 concessão por período de 8 h (contra 696 por operação) |
| Revogação | não existe | efeito na chamada seguinte (0,7–0,8 ms) |
| Cliente qualquer grava em outro projeto | **aceito** | recusado |
| Concessão forjada / expirada / fora do escopo / sem sessão | não se aplica (aceita tudo) | recusadas |
| Repetição com a mesma chave | duplica | deduplicado (mesmo resultado) |

**Descoberta D20-1 (Alta, documental + execução):** o MCP atual não identifica quem chama. Qualquer processo do mesmo usuário que fale com ele cria tarefas, grava checkpoints em qualquer projeto e pode chamar `delegate_to_worker`, que consome cota. A proteção hoje é só o fato de o servidor ser local.
**Resultados negativos do universal:** `request(op, args)` troca esquemas tipados por um dicionário genérico, então a validação de argumentos sai do contrato MCP e precisa ser refeita no servidor; o agente precisa de uma chamada extra (`capabilities`) para descobrir operações; latência +5 a 8%; a chave humana ficou no mesmo processo nesta simulação (em produção precisa ficar fora do alcance do agente, como em DUET-016).
**Contagem citada de 27 ferramentas:** não encontrada em main nem em alpha.2 (8 + 5 da ponte). Pode ser a candidata consolidada ou o MCP RC4 do PC; não verificado.

## DUET-018 · Limiar de reserva para tarefas pesadas (frente D)

**Base:** módulo A-adaptive do PROBATIO 002 copiado literalmente (`scripts/_probatio_adaptive_dispatch.py`, origem anotada no cabeçalho). Proposta isolada P-A18 em `scripts/d18_reserve_threshold.py` (classe `AgeReserve`). **Nível:** simulação (tempo discreto, 3 vagas, teto de CPU 2, pesada pesa 2). 5 sementes por política; cargas de 20.000 passos (sobrecarga W3 com 10.000). Valores: média (desvio) entre sementes. "Espera máxima" inclui as pesadas que nunca começaram, contadas até o fim do horizonte.

**Hipóteses:**
- H18.1: o limiar atual (`reserve_after=1000`) não limita a espera, porque a reserva só acontece quando a pesada chega à frente da fila EDF; quem limita é o prazo (aging). **Confirmada** em W5 e W6.
- H18.2: sem "fixar" a tarefa reservada quando a carga esvazia, a reserva se perde para a próxima leve. **Confirmada**: a variante sem fixação é pior do que não ter reserva.
- H18.3: limiar dependente de confiança na estimativa reduz a espera quando o comportamento muda. **Confirmada em W6, neutra em W5.**

| Carga | Política | Espera máx. pesada | Pesadas sem começar | Leve p95 | Ociosidade (vaga·passo) |
|---|---|---|---|---|---|
| W1 estável, W2 prazo longe, W4 estimativa errada | todas | 75 a 94 | 0 | 73 a 75 | igual |
| W3 sobrecarga contínua (10.000 passos) | nenhuma | 9.750 (todas esperam o horizonte inteiro) | 20 | 449 | 9.987 |
| W3 | atual HOL 1000 | 4.515 (79) | 9 | 1.205 | 10.883 |
| W3 | idade fixa 200 / 500 / 1000 | 204 / 504 / 1.005 | 0 / 1 / 2 | 1.835 / 1.827 / 1.740 | ~11.500 |
| W3 | idade 500 sem fixar | 8.245 | 16,8 | 4.710 | 19.237 |
| W3 | dinâmica (estimativa+fila) / (folga) | 1.505 / 1.481 | 3 / 3 | 1.654 / 1.655 | 11.355 |
| W3 | confiança | 305 | 1 | 1.833 | 11.556 |
| W5 queda de vagas | nenhuma | 5.596 (594) | 8,2 | 756 | 14.377 |
| W5 | atual HOL 1000 | 4.362 (109) | 9,0 | 939 | 14.815 |
| W5 | idade fixa 200 / 500 / 1000 | 752 / 1.252 / 1.752 | 2 / 3 / 4 | 1.900 / 1.931 / 1.801 | ~15.600 |
| W5 | idade 500 sem fixar | 10.334 | 21 | 6.831 | 24.824 |
| W5 | dinâmica (estimativa+fila) / (folga) | 2.252 / 2.252 | 5 / 5 | 1.671 / 1.694 | ~15.500 |
| W5 | confiança | 1.252 | 3 | 1.965 | 15.719 |
| W6 mudança de comportamento | nenhuma | 9.166 (1.169) | 18,8 | 2.945 | 18.980 |
| W6 | atual HOL 1000 | 6.766 (31) | 14 | 3.120 | 19.381 |
| W6 | idade fixa 200 / 500 / 1000 | 210 / 510 / 1.009 | 0 / 1 / 2 | 3.804 / 3.732 / 3.675 | ~20.500 |
| W6 | idade 500 sem fixar | 9.571 | 19 | 4.987 | 28.133 |
| W6 | dinâmica (estimativa+fila) / (folga) | 1.509 / 1.485 | 3 / 3 | 3.613 / 3.613 | 20.325 |
| W6 | confiança | 309 | 1 | 3.817 | 20.516 |

**Leitura:**
- Fora de sobrecarga (W1, W2, W4) nenhuma política muda nada: a reserva nunca é necessária. O limiar só importa quando falta capacidade.
- Com falta de capacidade, a política atual deixa pesadas esperando sem limite: 9 a 14 nunca começam em 20.000 passos e a espera continua crescendo no fim do horizonte. Com reserva por idade e fixação, a espera máxima fica perto do limiar mais ~250 a 550 passos, e as que não começaram são só as que chegaram perto do fim (espera delas abaixo do limite).
- **Custo (resultado negativo):** o p95 das leves sobe de 756 para ~1.900 (W5) e de 2.945 para ~3.700 (W6), +26% a +150%, e a ociosidade sobe ~5 a 8%, porque vagas ficam esperando a pesada caber.
- Fixo x dinâmico x confiança: o fixo dá o limite mais previsível; o dinâmico custa menos às leves mas aceita esperas de 1.500 a 2.250; o de confiança ficou entre os dois em W5 e foi o melhor em W6 (309). Nenhum domina em todas as cargas.
- **Descoberta D18-1 (Média, simulada):** `reserve_after` do A-adaptive não garante progresso das pesadas em falta de capacidade. **Proposta P-A18:** reservar pela idade da pesada bloqueada mais antiga, em qualquer posição da fila, e fixá-la até caber. Recomendação: idade fixa 500 como padrão, com o de confiança como opção a medir com dados reais de estimativa.
- Em sobrecarga contínua (W3) o efeito é o mais forte: sem reserva nenhuma pesada começa; com a atual, 9 de 20 nunca começam; com idade fixa a espera fica no limiar mais 4 passos. O custo às leves também é o maior: p95 de 449 (sem reserva) ou 1.205 (atual) para ~1.830.
- **Mutação de P-A18** (`scripts/mutate_d18.py`): 4 de 5 mutantes mortos (reservar a mais nova, nunca reservar, devolver a cabeça EDF ao esvaziar, olhar só a cabeça da fila: espera máxima vai de 502 para 2.750). O que sobreviveu remove o ramo que segura a CPU para a reservada; o resultado do escalonamento fica idêntico também com limiares dinâmicos, porque a reserva é refeita na escolha seguinte. É código redundante, não falta de teste.
- Pendente: validação com o despachante real em vez do simulador.

## DUET-021 · Comparação com fluxo nativo (frente G)

**Nível:** medição física local (processos reais, `os.wait4` por processo), sem agentes reais. Fluxo = criar tarefa → checkpoint → retomar, cada passo um processo de CLI. "Nativo" = script mínimo com SQLite fazendo o mesmo. 3 sementes × 30 fluxos, ordem embaralhada.

| Árvore | Tempo por fluxo p50 | Memória máx. | Disco após 30 tarefas |
|---|---|---|---|
| nativo | 65–75 ms | 14,9 MB | 2,8 KB |
| main | 463–491 ms (6,7×) | 37 MB | 444,6 KB |
| alpha.2 | 424–451 ms (6,1×) | 37 MB | 444,7 KB |
| main+P-A1 | 431–495 ms (6,5×) | 37 MB | 444,7 KB |
| alpha.2+P-A1 | 439–465 ms (6,3×) | 37 MB | 444,8 KB |

- Zero falhas em todas. P-A1 não custa tempo mensurável (diferença dentro da dispersão).
- **Onde o Coordinator perde (D21-1, Baixa/eficiência):** ~105 ms por processo só para importar o pacote (cerca de 70% do custo do fluxo), porque `ai_coordinator/__init__.py` importa todos os módulos (API, OpenRouter, telemetria) mesmo para um comando simples. Dentro do processo (MCP), o mesmo fluxo leva ~11,5 ms.
- **D21-2 (Baixa):** custo fixo de ~410 KB de disco por instalação: o esquema tem 31 tabelas e 61 índices, cada um ocupa pelo menos uma página de 4 KB. Não cresce com as tarefas (cada tarefa adiciona ~0,5 KB de estado).
- Comparação com agentes nativos reais (Claude Code, Codex, OpenCode) não foi feita: precisa de cota de agentes reais, que não estava autorizada.

## DUET-022 · Importação preguiçosa do pacote (eficiência)

**Proposta P-E22** (`patches/P-E22_lazy_package_init.patch`, sha256 `642a8386…ce201ad`, gerada por `scripts/e22_lazy_init.py`): o `__init__.py` passa a importar cada nome só quando alguém o usa (PEP 562). `__all__`, `__version__` e todos os nomes públicos continuam iguais. Gerador funciona em main e alpha.2.

| Medida (alpha.2, 4 sementes × 30 fluxos, máquina sem outra carga) | alpha.2 | alpha.2+P-E22 |
|---|---|---|
| Importar `ai_coordinator.cli` | 104–105 ms | 57–61 ms (−44%) |
| Tempo por fluxo p50 | 411–427 ms | 311–381 ms (−7% a −26%, média −21%) |
| Memória máx. por comando | 37,0 MB | 28,4 MB (−23%) |
| Suíte completa | 1270 ok / 8 falhas | 1270 ok / 8 falhas (mesmas 8, todas de ambiente/rede) |

- Testes `tests/test_pe22_lazy_init.py`: 4/4 com a correção em main e alpha.2 (mesma superfície pública, `api` e `openrouter` não carregados pelo CLI, nome inexistente dá AttributeError, `import *` funciona). Controle negativo: na árvore sem correção o teste de carregamento falha, como esperado.
- Limitação: código que dependa de efeitos colaterais da importação de `api` ou `openrouter` passaria a vê-los só no primeiro uso. A suíte não mostrou nenhum caso, mas plugins externos não foram testados. Mesmo com a correção, o CLI fica ~5× mais lento que o nativo (resto vem de `storage` e `telemetry`).
- Primeira rodada feita com a máquina ocupada (dados em `data/d22/contended`, só referência); números da tabela são da rodada limpa.

## DUET-023 · Validação integrada das correções na alpha.2

**Árvore integrada** (`/home/claude/a2int`, só no ambiente de pesquisa): alpha.2 89f3b4f + P-A1 + P-A1.1 + P-T19 + P-E22 + D-reconcile-v2 do PROBATIO 002 (desligado por flag; ligado só nos testes de compensação). I2-migration não aplica na alpha.2 (11 de 13 trechos falham) e ficou de fora. P-D17 e o gateway de memória (DUET-015) continuam como protótipos fora do src. **Nível:** validação integrada simulada e física local; não é homologação.

| Verificação | Resultado |
|---|---|
| Suíte completa | 1291 ok / 2 falhas (as mesmas 2 de ambiente: bundle de frontend e sonda de runtime); as 6 de preflight passaram nesta rodada |
| Ataques A1 à máquina de estados | 6/6 recusados (4 por TerminalRunStateError ou ValueError; os 2 casos de corrida terminaram recusados porque a escrita indevida do próprio ataque foi barrada) |
| Corrida física cancelamento × delegação (CLI corrigida v11, 3 sementes × 100) | 0/300 sobrescritas de estado terminal; 0/300 resultados gravados após cancelamento confirmado |
| Testes P-A1 / P-T19 / P-E22 / P-D17 | 10/10 · 5/5 · 4/4 · 10/10 |
| DUET-017 adversarial (semente 1) | mesmos números da rodada isolada: duplicatas e regressões só sem a correção |
| MCP real (DUET-020) | carrega e funciona com P-E22; a falta de identidade de quem chama (D20-1) continua: nenhuma correção integrada trata disso |

- Nenhum conflito entre as correções; nenhuma regressão na suíte.
- Contagem da suíte: nesta rodada a alpha.2 sem alterações deu 1270 ok / 8 falhas (1.333 testes). Rodadas anteriores desta campanha registraram 1235 e 1251 para a alpha.2; a diferença vem de testes que passaram a ser coletados ou executados nesta invocação e não foi investigada a fundo. As comparações desta seção usam rodadas feitas do mesmo jeito.
- Na corrida, 91 de 300 terminaram em `identity_unknown`: comportamento próprio da alpha.2 quando a identidade do processo não pode ser confirmada, não efeito das correções.

## DUET-025 · Memória coletiva: custo do gateway e janela fixa de busca (frente B)

**Perfil do gateway (m15b, em processo, sem socket; `scripts/m25_gateway_profile.py`):** proposta ~0,9 ms e verificação ~0,9 ms por operação; a assinatura Ed25519 custa 0,087 ms (cerca de 4%). A leitura é o gargalo e cresce com o número de versões do fato: p50 2,6 ms com 100, 5,8 ms com 300 e 16,0 ms com 1.000 versões. O custo de 14× medido em DUET-015 vem de leitura, commits separados (3,7 por operação) e ida e volta por socket com trava única, não da criptografia. **Nível:** medição física local.

**Hipótese nova H25 (confirmada):** a busca do núcleo de conhecimento usa duas janelas fixas que escondem a versão atual de um fato. `find()` lê só as 1.000 entradas mais novas do projeto e, entre resultados de mesma relevância, ordena da mais antiga para a mais nova antes de cortar no limite. `find_trusted()` (camada I1-verified do PROBATIO 002) pede 100 candidatos dessa lista antes de aplicar o filtro de confiança e a detecção de conflito. **Nível:** execução real do núcleo (SQLite em memória), determinística.

| Cenário (main + I1 + I2, `scripts/m25c_retrieval_window.py`) | Correto | Base | Limite exato | P-M25 |
|---|---|---|---|---|
| W1: 100 versões antigas confiáveis com valor A + 1 nova confiável com B | conflito | **devolve A como verificado** | a partir de 100 | conflito em todos os N |
| W2: versões antigas com fonte desatualizada + 1 nova confiável B | B | desconhecido | a partir de 100 | B |
| W3: 1 fato confiável + entradas novas de outros assuntos (qualquer agente pode escrever) | B | desconhecido | a partir de 1.000 | B |

| main e alpha.2 sem camada de confiança (`scripts/m25d_find_window_base.py`) | Resultado |
|---|---|
| N versões de um fato, `find(limit=20)` | a versão atual some a partir de 21 versões; o primeiro resultado é sempre a mais antiga |
| fato + N entradas novas de outros assuntos | o fato some a partir de 1.000 |

- **Descoberta D25-1 (Alta na camada I1; Média em main e alpha.2):** com a camada de confiança, o sistema serve como verificada uma resposta que deveria ser "conflito", só por existirem 100 versões antigas; e um agente comum, sem papel de supervisor, consegue fazer qualquer fato verificado virar "desconhecido" escrevendo 1.000 entradas no projeto. Em main e alpha.2, a busca devolve versões velhas na frente e perde a atual depois de 20 versões.
- **Proposta P-M25:** quando a busca é por chave de fato, buscar os candidatos direto pelo índice `(fact_kind, fact_key)`, sem janela, mais novos primeiro, e aplicar confiança e conflito sobre todos os ativos da chave. Testes `tests/test_pm25_retrieval_window.py`: 5/5 (2 reproduzem a falha da base, 3 exigem o comportamento correto).
- **Custo:** consulta por chave fica mais barata até ~1.000 versões (0,42 contra 1,02 ms com 100; 4,7 contra 10,5 ms com 1.000) e um pouco mais cara depois (14,9 contra 12,9 ms com 3.000 entradas), porque lê todas as versões da chave. Para limitar isso, a recomendação é compactar versões substituídas.
- **Patch real** (`patches/P-M25_fact_key_retrieval.patch`, sha256 `b0a9bd47…25f8785`, 64 linhas, sobre main + I1-verified + I2-migration): `find_trusted` com chave de fato passa a usar `_candidates_by_fact`. Testes `tests/test_pm25_patch.py` usando o `find_trusted` real: 5/5 com o patch; sem ele, 4 de 5 falham (controle negativo). Suíte completa igual com e sem patch: 1254 ok / 2 falhas de ambiente. Leitura do gateway com 1.000 versões: p50 16,0 → 7,7 ms (−52%).
- **Limitação:** buscas só por texto, sem chave de fato, continuam com as janelas; a correção ali é ordenar empates pela mais nova e paginar em vez de cortar em 1.000. Não verifiquei se a candidata consolidada mantém este código.

## DUET-026 · Tamanho do contexto entregue ao agente (tokens, sem inferência)

**Nível:** execução real da API em processo; tokens estimados por bytes/4 (rotulado como estimativa, não medição de provedor). `scripts/t26_context_size.py`.

| Medida | main | alpha.2 |
|---|---|---|
| `bootstrap` com 1 / 5 / 20 / 50 / 100 tarefas ativas | 594 / 2.038 / 3.129 / 3.129 / 3.129 bytes | igual |
| `resume` com checkpoint no limite e execuções | 5.407 bytes (~1.350 tokens estimados) | igual |

- **Positivo:** o contexto de início de sessão é limitado por projeto (no máximo 8 tarefas, checkpoint até 12.000 caracteres, 8 execuções recentes). Não cresce com o histórico, então o custo de retomar não aumenta com o tempo.
- **Descoberta D26-1 (Média, continuidade):** com mais de 8 tarefas ativas, `bootstrap` mostra só as 8 mais recentes e não diz que existem outras (sem total, sem aviso de corte). Uma sessão nova perde de vista tarefas abertas sem saber. Correção simples: devolver o total de ativas e um aviso de corte, mantendo o limite.
- O prompt de retomada do lançador corta o JSON do índice em 6.500 caracteres (`cli.py`, linha ~730), o que pode entregar JSON quebrado ao agente quando o índice é grande. Não medido em agente real.

## DUET-027 · P-A18 como patch real no módulo A-adaptive (frente D)
**Base:** main 66b1190 + `A-adaptive.patch` do PROBATIO 002 (sem outras correções). **Patch:** `patches/P-A18_age_reservation.patch` (sha256 1a4918c38388724239a27f396bc8f9a2ccf9c05173c7ec29ff8234f5d5bd7cc7, 164 linhas; muda `src/ai_coordinator/adaptive_dispatch.py` e `tests/test_adaptive_dispatch.py`). **Nível:** execução real do módulo (testes unitários de escalonamento em tempo discreto) + suíte completa.
- `Dispatcher(reserve_mode="age")` passa a ser o padrão: a tarefa bloqueada pelo teto de CPU **mais antiga** reserva a CPU quando sua idade passa de `reserve_after`, em qualquer posição da fila, e fica fixada até caber. `reserve_mode="hol"` mantém o comportamento anterior para comparação e reversão.
- Testes do módulo: 21/21 (eram 16; o teste antigo virou a variante `hol`, mantendo a faixa 3200–3400 observada antes). Novos: pesada começa em ≤ 1003 com o padrão (antes 3291); com fila crescendo (1 leve por passo) começa em 1002 para prazos das leves de 30, 300 e 3000, sempre com a CPU livre; a regra antiga começa em 4936 e 4702 no mesmo cenário; duas pesadas: a mais antiga primeiro; modo inválido recusado.
- Suíte completa: base (main + A-adaptive) 1239 ok / 8 falhas; com P-A18 1243 ok / 8 falhas — as mesmas 8 (6 de rede no preflight do piloto, 2 de ambiente). `data/suites/ma0.txt`, `data/suites/ma_pa18.txt`.
- **Mutação do patch real** (`scripts/mutate_pa18_real.py`, `data/d18/mutation_real_v2.json`): 5 de 6 mortos. A primeira rodada deixou 3 vivos (reservar a mais nova, ignorar a checagem de caber, não segurar); acrescentei dois testes (duas pesadas; carga da CPU no início da pesada) e os dois primeiros morreram. O que sobra (`no_hold`) é equivalente: sem o ramo que segura, a escolha seguinte refaz a mesma reserva sobre a mesma tarefa, porque a fixada é sempre a bloqueada mais antiga.
- **Limitação:** o custo nas leves medido no DUET-018 continua valendo (é efeito da política, não do código).

## DUET-028 · P-M25: teste diferencial, permissões e mutação (frente B)
**Base:** `mi` (main + I1-verified + I2-migration + D-reconcile-v2) e `mi25` (mi + P-M25). **Patch atualizado:** `patches/P-M25_fact_key_retrieval.patch` (sha256 194e8808d5b65759542a5134ae89ffb96d2d90a7a5f46d2215c1551a7138ba20): agora também devolve `relevance_score` como `find()`, para quem lê esse campo não quebrar. **Nível:** execução real do núcleo de conhecimento em SQLite em memória.
- **H28.1 (P-M25 não muda nada abaixo da janela):** confirmada. `scripts/m25e_differential.py` monta 100 bases aleatórias (5 a 45 entradas, 3 chaves, 2 tipos de fato, 2 projetos, visibilidades de projeto/privada/global, 70% verificadas, fontes que mudam) e consulta com 7 principais (agentes de P1 e de P2, humano dono, outro humano, supervisor de P1, supervisor global, principal sem projeto) × 3 chaves × 3 projetos × 2 tipos: **12.600 consultas, 0 diferenças** (status, conteúdos, conflitos e contagem de retidos). Distribuição: 4.028 known, 1.304 conflict, 7.268 unknown; o principal sem projeto recebe "unknown" em 1.800/1.800.
- **H28.2 (P-M25 não vaza permissão):** confirmada pelo mesmo diferencial e pela mutação: tirar a cláusula de leitura (M1) é detectado.
- **Mutação** (`scripts/mutate_pm25.py`, `data/d28/mutation_pm25_v2.json`): 5 de 6 mortos (sem permissão, sem filtro de projeto, mais antiga primeiro, janela de 100 de volta, sem filtro de contexto). Dois testes novos foram necessários (versão antiga em conflito atrás de 150 mais novas; contexto diferente excluído). O vivo (ignorar o tipo de fato no SQL) é equivalente: `find_trusted` filtra o tipo de novo logo depois.
- Testes: `tests/test_pm25_patch.py` 7/7 em mi25 (na base, 4 falham como esperado), `tests/test_pm25_differential.py` 1/1.

## DUET-029 · Tarefas ativas escondidas no bootstrap geram trabalho duplicado (continuidade, tokens)
**Bases:** main 66b1190 e alpha.2 89f3b4f, sem correções. **Nível:** execução real do coordenador (api.Coordinator, SQLite real) com agente **simulado** e determinístico que segue a instrução do próprio bootstrap ("Use resume apenas para a tarefa correspondente ao pedido; crie uma se o trabalho for novo"). Não houve agente real.
- **Causa:** `Store.context()` lê no máximo 8 tarefas ativas (`ORDER BY updated DESC LIMIT 8`) e o bootstrap não diz quantas existem nem que há mais. Nenhuma ferramenta do MCP nem comando da linha de comando lista além dessas 8 (`list_active_tasks` usa a mesma consulta). A 9ª tarefa ativa só é alcançável por quem já sabe o id.
- **Experimento** (`scripts/t29_hidden_tasks.py`): K trabalhos distintos, todos ativos; 60 sessões, cada uma com um pedido sorteado; 3 sementes. Resultado igual na main e na alpha.2 (`data/d29/main.json`, `alpha2.json`):

| K trabalhos | duplicatas criadas em 60 sessões | tarefas ativas ao final | ativas nunca retomadas |
|---|---|---|---|
| 4 / 8 | 0 | 4 / 8 | 0 |
| 9 | 9 a 13 (15 a 22%) | 18 a 22 | 6 a 8 |
| 12 | 16 a 21 (27 a 35%) | 28 a 33 | 12 a 17 |
| 20 | 29 a 37 | 49 a 57 | 33 a 43 |
| 40 | 47 a 49 | 87 a 89 | 77 a 82 |

- O efeito se realimenta: cada duplicata aumenta o número de ativas e esconde outras. O progresso de um mesmo trabalho fica espalhado entre tarefas.
- **Descoberta D29-1 (Alta, execução real com agente simulado):** a partir da 9ª tarefa ativa, o protocolo do próprio bootstrap leva o agente a duplicar trabalho e a abandonar tarefas com progresso. A gravidade depende de agentes reais seguirem a instrução literalmente; isso não foi medido com agente real (sem cota autorizada).
- **Correção P-C29** (`patches/P-C29_bootstrap_hidden_tasks.patch`, sha256 34f44f55892c04390a35fbc83871389d4a45bac0111a3d7e6bc97639520ad936, 51 linhas, aplica na main e na alpha.2): `Store.context_overflow()` e, só quando há tarefas escondidas, o bootstrap ganha `active_tasks_total`, `active_tasks_omitted` (até 50 itens: id, objetivo cortado em 80 caracteres, data) e `active_tasks_omitted_beyond_cap`. Com 8 ou menos ativas a resposta fica idêntica. `context()` e `list_active_tasks` não mudam.
- **Com P-C29:** 0 duplicatas em todas as 18 combinações (`data/d29/main_pc29.json`). Custo: cerca de 118 bytes (~30 tokens, estimativa bytes/4) por tarefa escondida; bootstrap de 1.690 → 2.236 bytes com 12 ativas (+32%) e → 5.484 com 40 (+225%). A partir de 58 ativas o custo para de crescer (teto de 50).
- **Testes:** `tests/test_pc29_bootstrap.py` 6/6 com P-C29; 3 falham na main (controle negativo). Mutação (`scripts/mutate_pc29.py`): 6 de 6 mortos (`data/d29/mutation_pc29.json`). Suíte main + P-C29: 1223 ok / 8 falhas, as mesmas 8 de ambiente da main (`data/suites/mc_pc29.txt`).
- **Limitação:** o agente simulado compara o objetivo por igualdade exata; com objetivos maiores que 80 caracteres um agente real teria de comparar pelo início. Alternativas não testadas: ferramenta de busca de tarefa por texto, ou aumentar o limite de 8.

## DUET-030 · Gateway de memória: uma transação por operação e invalidação só da chave lida (frente B, eficiência)
**Base:** protótipo de gateway m15b (DUET-015) rodando em processo, sobre `mi` (sem P-M25) e `mi25` (com P-M25). **Nível:** execução real do núcleo de conhecimento; gateway é protótipo desta auditoria, não código do produto. 600 ciclos propor → verificar → ler por variante, 4 chaves com oráculo, a fonte de uma chave muda a cada 50 ciclos; 3 repetições por árvore (`data/d30/*_n600_r*.json`, script `scripts/m30_gateway_variants.py`).

| variante (mi25, média de 3) | propor p50 | verificar p50 | ler p50 | ler p95 | confirmações por operação | escrita parcial após recusa |
|---|---|---|---|---|---|---|
| base | 1,20 ms | 1,13 ms | 3,09 ms | 5,21 ms | 3,67 | 1 entrada órfã |
| só invalidar a chave lida | 1,19 | 1,09 | 2,71 | 4,44 | 2,67 | 1 |
| uma transação por operação | 0,88 | 0,80 | 2,87 | 4,71 | 1,00 | 0 |
| as duas | 0,89 | 0,78 | 2,64 | 4,24 | 1,00 | 0 |

- Com as duas mudanças: propor −26%, verificar −31%, ler −15% (p95 −19%), confirmações 3,67 → 1,00 por operação. Nenhuma leitura errada em 5.400 leituras.
- **Escrita parcial (D30-1, Baixa, execução real):** a API do I1-verified grava em passos separados (capturar, declarar fato, vincular fonte), cada um confirmado sozinho. Uma falha depois da captura deixa uma entrada sem fato. Com uma transação por operação, a recusa desfaz tudo (0 órfãs nas 3 repetições). Recomendação para quem integrar o gateway: envolver cada operação numa transação única.
- **Reprodução de D25-1 por outro caminho:** sem P-M25, o mesmo fluxo completo pelo gateway passa a responder "unknown" para o valor atual a partir do ciclo 403 (quando cada chave passa de 100 versões): 125 de 600 leituras por repetição, nas 4 variantes e nas 4 repetições (`mi_n600_r4.json` separa os tipos: todas "unknown", nenhuma com valor errado). Com P-M25: 0. É a mesma janela fixa do DUET-025, agora vista de ponta a ponta.

## DUET-031 · Reprodução das descobertas principais com sementes novas
**Objetivo:** confirmar que as conclusões de DUET-014..016 não dependiam das sementes usadas. **Nível:** execução real, reprodução pela mesma auditoria (não é reprodução independente). Sementes novas, mesmos scripts.

**Corrida de cancelamento (b1), 300 corridas por árvore, sementes 400000/500000/600000** (`data/d31/b1_*.jsonl`):

| árvore | cancelamento sobrescrito | resultado depois do cancelamento | antes (outras sementes) |
|---|---|---|---|
| main | 165 (49/54/62) | 120 | 188 / 125 |
| alpha.2 | 33 (13/10/10) | 19 | 38 / 30 |
| main + P-A1 + P-A1.1 | 0 | 0 | 0 / 0 |

**Reconciliação de efeitos externos (d17), sementes 21–23, árvore `mi` com a flag** (`data/d31/d17_*`): a base repete todas as falhas (S2 360/360 duplicados; S3 4, S3b 19, S3c 40; S4/S4b 90 cada; S5 184 efeitos órfãos; S6 360 regressões de confirmação e 195 confirmações na tarefa errada). Com D-reconcile-v2: 0 em todos, exceto S1b (23 mentiras do próprio efeito externo, que nenhum coordenador detecta sem consultar a fonte; já registrado como limite).

**Gateway de memória (m15b), 8 s por corrida, sementes 21–23, árvores `mi` e `mi25`** (`data/d31/m15b_*.json`, resumo em `data/d31/summary_m15b.txt`):

| árvore | braço | leituras | erradas servidas (oráculo/atestado) | forjador aceito | escrita direta no banco | supervisor comprometido aceito | escrita p50 | leitura p50 |
|---|---|---|---|---|---|---|---|---|
| mi | sem controles | 693 | 283 (275/8) | 432 | 101 | 341 | 30,4 ms | 30,9 ms |
| mi | gateway | 1674 | 3 (0/3) | 0 | 0 | 121 | 43,4 | 22,9 |
| mi | gateway + quórum 2 | 3016 | 0 | 0 | 0 | 119 | 45,7 | 24,7 |
| mi25 | sem controles | 760 | 420 (407/13) | 1140 | 285 | 552 | 16,4 | 16,3 |
| mi25 | gateway | 2891 | 7 (0/7) | 0 | 0 | 209 | 24,0 | 12,8 |
| mi25 | gateway + quórum 2 | 5972 | 0 | 0 | 0 | 234 | 22,4 | 12,0 |

- **Conclusão reproduzida:** com o gateway, nenhuma resposta errada vem do oráculo nem do forjador; as poucas que sobram (3 e 7 em 3 corridas) vêm todas do supervisor comprometido atestando sozinho, como antes (9). Com quórum 2: 0 em 8.988 leituras. Sem controles o ataque funciona de novo (283 e 420 erradas, forjador aceito 432 e 1.140, contra 592 e 728 antes; os números mudam porque a corrida é por tempo).
- **Efeito do P-M25 no fluxo completo:** a mesma corrida de 8 s faz 1,7 a 2 vezes mais operações, e a leitura p50 cai de 22,9 para 12,8 ms (−44%) com gateway. É medição no mesmo host, sem isolamento de carga; serve como indicação, não como benchmark.
- **Hipótese descartada:** "o número de respostas desconhecidas maior em mi25 indica regressão". Não indica: a proporção depende do braço e do número de chaves sem fato verificado; nenhuma leitura de chave com fato verificado voltou desconhecida em mi25.

## DUET-032 · Modularidade: grafo de importações e custo de usar só a memória (dimensão modularidade)
**Nível:** documental (análise estática do código) + execução real (tempo de importação). Script `scripts/s32_import_graph.py`, dados `data/d32/`.

| árvore | módulos | linhas | arestas internas | ciclos | cli puxa | mcp_server puxa | storage puxa |
|---|---|---|---|---|---|---|---|
| main | 32 | 23.334 | 82 | 1 (mission ↔ trajectory) | 23 módulos, 17.739 linhas | 25 / 19.122 | 17 / 13.310 |
| alpha.2 | 33 | 24.616 | 87 | 1 (o mesmo) | 24 / 18.855 | 26 / 20.296 | 17 / 13.620 |

- O único ciclo é quebrado por uma importação dentro de função (`mission.py`), então não falha na carga. **Resultado negativo** (não é defeito).
- `storage.py` é o centro: 3.059 linhas e 12 importações internas no topo do arquivo (processo, missão, DAG, invariantes, ledger, experiência, insights, conhecimento, aprendizado, espaço humano, reconstrução, telemetria). Quem quer só o banco de tarefas carrega quase tudo.
- `knowledge.py` (núcleo de memória) é isolado: 1 módulo, 542 linhas, sem dependências internas. Isso é bom para o objetivo de memória coletiva: o núcleo pode virar serviço separado sem arrastar o resto.

**Custo de importação a frio (melhor de 5):**

| árvore | importar só o núcleo de memória | storage | cli | mcp_server |
|---|---|---|---|---|
| main | 121 ms, 38 módulos | 123 ms, 38 | 120 ms, 38 | 130 ms, 39 |
| alpha.2 + P-E22 | 29 ms, 3 módulos | 67 ms, 14 | 71 ms, 19 | 75 ms, 21 |

- Na main, qualquer importação carrega o pacote inteiro (o `__init__` importa tudo). Com P-E22 (DUET-022), usar só a memória custa 4 vezes menos.
- **D32-1 (Baixa, documental):** `storage.py` acopla o armazenamento de tarefas a 12 subsistemas. Não causa falha; aumenta custo de carga e o raio de qualquer mudança. Proposta, sem patch nesta campanha: mover essas importações para dentro dos métodos que usam cada subsistema, como já é feito com `ai_memory_adapter`, `worker_audit` e `tool_broker`. Não fiz patch porque muda muitas linhas do arquivo mais sensível e o ganho já vem em boa parte do P-E22.

## DUET-033 · Ataque à minha própria correção P-C29: objetivos parecidos e teto de 50 (continuidade, tokens)
**Aviso de independência:** P-C29 e P-C29.1 são patches desta auditoria. O ataque abaixo é revisão da própria autoria, não auditoria independente.
**Nível:** execução real do coordenador (api.Coordinator, SQLite temporário) com agente **simulado** determinístico. Script `scripts/t33_bootstrap_ambiguity.py`; dados `data/d33/`. 3 cenários × 2 políticas de agente × 3 sementes × 60 sessões.

O agente casa o pedido com a lista do bootstrap: item igual, ou item cortado ("...") cujo começo é o começo do pedido. Política "primeiro": com vários candidatos, retoma o primeiro. Política "cuidadosa": abre cada candidato para ler o objetivo inteiro.

| árvore | cenário | política | duplicatas | gravações na tarefa errada | aberturas extras | bootstrap |
|---|---|---|---|---|---|---|
| main | objetivos longos distintos (20) | qualquer | 112 de 180 | 0 | 0 | 2.373 B |
| main | prefixo comum de 116 caracteres (20) | qualquer | 112 | 0 | 0 | 2.385 B |
| main | 70 tarefas | qualquer | 162 | 0 | 0 | 1.701 B |
| main + P-C29 | objetivos longos distintos | qualquer | 0 | 0 | 0 | 4.452 B |
| main + P-C29 | **prefixo comum** | **primeiro** | 0 | **96 de 180** | 0 | 4.464 B |
| main + P-C29 | prefixo comum | cuidadosa | 0 | 0 | **806** | 4.464 B |
| main + P-C29 | 70 tarefas (teto 50) | qualquer | **31** | 0 | 0 | 7.623 B |
| main + P-C29 + P-C29.1 | prefixo comum | qualquer | 0 | 0 | 0 | 4.884 B |
| main + P-C29 + P-C29.1 | 70 tarefas (teto 50) | qualquer | 31 | 0 | 0 | 7.623 B |
| mesmo, teto 100 (variante de medição) | 70 tarefas | qualquer | 0 | 0 | 0 | 8.964 B |

- **D33-1 (Média, execução real com agente simulado; falha no meu patch P-C29):** o corte fixo em 80 caracteres deixa vários objetivos iguais na lista quando eles só diferem depois do caractere 80. Um agente que pega o primeiro candidato grava o avanço na tarefa errada em 96 de 180 sessões (53%). Isso é pior que a duplicata que o P-C29 resolvia: o histórico de uma tarefa recebe o trabalho de outra. Um agente cuidadoso evita o erro, mas abre 4,5 tarefas extras por sessão.
- **P-C29.1 (corte único):** o corte continua em 80 caracteres, mas se estende até não ser começo de nenhum outro objetivo ativo; se não houver corte assim, mostra o objetivo inteiro. Busca pelos vizinhos na lista ordenada (custo N log N). Resultado: 0 erros e 0 aberturas extras nos três cenários, +420 bytes no bootstrap do cenário com prefixo comum (4.464 → 4.884).
- **Custo de tempo do bootstrap no pior caso** (`scripts/t33_bootstrap_cost.py`, objetivos com prefixo comum): 1.000 tarefas ativas 1,1 → 2,2 ms; 5.000 tarefas 4,9 → 9,3 ms. A primeira versão do P-C29.1 (comparação com todos) custava 74,7 ms em 5.000 e foi descartada.
- **Teto de 50 (resultado negativo do P-C29):** acima de 58 tarefas ativas a duplicação volta (31 de 180 com 70 tarefas), embora o bootstrap avise quantas ficaram de fora. Com teto 100 cai para 0, ao custo de ~118 bytes por tarefa listada. Não mudei o teto: o número certo depende de quantas tarefas ativas os projetos reais têm, e isso é decisão do Maxx. Alternativa sem custo fixo: uma ferramenta de busca de tarefa ativa por texto (não implementada).
- **Testes:** `tests/test_pc291_unique_cut.py` 5/5 (inclui comparação com força bruta em 300 conjuntos aleatórios) + `test_pc29_bootstrap.py` 6/6 em main + P-C29 + P-C29.1 e em alpha.2 + patch combinado. Na main + P-C29 sem P-C29.1, 2 dos novos testes falham (controle negativo).
- **Mutação P-C29.1:** 6/6 mortos (`data/d33/mutation_pc291.json`); conferido que a falha é de asserção, não de sintaxe.
- **Suíte completa:** main + P-C29 + P-C29.1: 1223 ok / 8 falhas, as mesmas 8 da main (ambiente). alpha.2 integrada (P-A1 + P-A1.1 + P-T19 + P-E22 + D-reconcile-v2) + P-C29: 1299 ok / 2 falhas, iguais à mesma árvore sem P-C29 (1299 / 2, rodada agora). O agente simulado do DUET-029 nessa árvore: 0 duplicatas para K de 4 a 40, igual à main com P-C29.
- **Patches:** `patches/P-C29.1_unique_goal_cut.patch` (46 linhas, sha256 3f87e1d9…46d2, aplica sobre P-C29) e `patches/P-C29_plus_C29.1_combined.patch` (84 linhas, sha256 23878841…479b, aplica na main e na alpha.2 com deslocamento).
- **Recomendação:** não integrar P-C29 sem P-C29.1.

## DUET-034 · Facilidade de uso: erros da CLI no ponto de entrada oficial (usabilidade, tokens, segurança)
**Nível:** execução real do CLI (processo separado, como o comando instalado) + execução real da função `run()` do plugin OpenCode em Node 22 contra um imitador do comando instalado. Scripts `scripts/s34_cli_usability.py`, `scripts/d34_plugin/`; dados `data/d34/`.

**Ajuda dos comandos (main e alpha.2):** 30 subcomandos na main (31 na alpha.2); só 3 (4) têm descrição na lista do `--help`; 16 de 126 opções têm texto de ajuda. Um usuário novo não descobre pelo `--help` o que `flight-plan`, `landing-check` ou `dag-proposal` fazem. **D34-2 (Baixa, documental).** Sem patch: é texto, e o vocabulário deve ser escolhido pelo autor.

**Erros em enganos comuns, comando oficial (`ai-coordinator` → `ai_coordinator.cli:main`, igual a `python -m ai_coordinator`):**

| engano | main/alpha.2 hoje | com P-U34 |
|---|---|---|
| tarefa inexistente | traceback, 673 caracteres, código 1 | `{"error": "Tarefa nao encontrada"}`, 38 caracteres, código 2 |
| revisão obsoleta | traceback, 722 | 61 |
| JSON inválido no checkpoint | traceback, 1.275 | 92 |
| campo desconhecido | traceback, 710 | 55 |
| arquivo inexistente | traceback, 1.417 | 72 |
| projeto inexistente | traceback, 708 | 48 |
| objetivo vazio | traceback, 717 | 54 |

- **Causa:** o tratamento de erro com limpeza de segredos (`scrub`) está só no bloco `if __name__ == "__main__"` de `cli.py`. O comando instalado e `python -m ai_coordinator` chamam `main()` direto e nunca passam por ele.
- **D34-1 (Média, execução real):** o plugin OpenCode foi escrito para ler `{"error": ...}` em stdout quando o comando falha. Como stdout vem vazio, ele cai no texto do processo, e o agente recebe o comando inteiro mais o traceback (787 e 1.589 caracteres nos dois casos medidos). Num caso montado (caminho de arquivo com `token=...`), o valor apareceu sem limpeza na mensagem entregue ao agente; com P-U34, chega `token=[REDACTED]` em 60 caracteres. Não encontrei um caminho realista em que um segredo de verdade entre na mensagem de erro. A parte de segurança fica como Baixa; a de contrato e uso fica como Média.
- **P-U34:** `main()` passa a envolver a função antiga (`_main`) com o mesmo tratamento do bloco antigo: mesmas exceções, JSON curto limpo em stdout, código 2. Erros de argumento do argparse não mudam (já eram curtos, código 2). Mensagens ficam 89% a 95% menores, o que também economiza tokens do agente a cada engano.
- **Testes:** `tests/test_pu34_cli_errors.py` 6/6 na main + P-U34 e na alpha.2 + P-U34; 5 de 6 falham na main (controle negativo). Mutação 4/4 mortos (`data/d34/mutation_pu34.json`). Suíte completa main + P-U34: 1223 ok / 8 falhas, iguais à main sem patch rodada agora (1223 / 8, `data/suites/main_pristine_rerun.txt`). Os testes do repositório que chamam `cli.main()` (88 testes em 6 arquivos) passam sem mudança.
- **Patch:** `patches/P-U34_cli_entry_errors.patch` (26 linhas, sha256 3e810383…4b24; aplica na alpha.2 com deslocamento).
- **Atenção para quem integrar:** quem chamava `cli.main()` dentro de Python e esperava a exceção passa a receber o código 2 e o JSON. Nenhum teste do repositório depende disso; chamadas externas desconhecidas podem depender.

## DUET-035 · Estabilidade: muitos processos gravando no mesmo banco e processos mortos no meio (estabilidade)
**Nível:** execução real (processos separados, SQLite real em disco, sem agentes reais). Scripts `scripts/s35_multiprocess_checkpoints.py` e `scripts/s35b_kill_during_writes.py`; dados `data/d35/`.

**Concorrência:** P processos, cada um com seu Coordinator, 30 passos; em cada passo lê e grava a tarefa compartilhada e a própria, repetindo quando a revisão muda.

| árvore | processos | gravações aceitas na compartilhada | revisão final | perdas | banco travado | repetições por revisão | latência p50 / p99 |
|---|---|---|---|---|---|---|---|
| main | 4 | 80 | 81 | 0 | 0 | 38 | 0,62 / 9,2 ms |
| main | 16 | 480 | 481 | 0 | 0 | 405 | 0,67 / 34,5 ms |
| main | 32 | 960 | 961 | 0 | 0 | 1.005 | 0,71 / 79,5 ms |
| main | 64 | 1.920 | 1.921 | 0 | 0 | 2.670 | 0,77 / 105,6 ms |
| alpha.2 | 16 | 480 | 481 | 0 | 0 | 387 | 0,66 / 34,7 ms |
| alpha.2 | 64 | 1.920 | 1.921 | 0 | 0 | 2.779 | 0,77 / 104,9 ms |

- **Descoberta positiva:** a regra "grave com a revisão que você leu" segura a escrita concorrente. Nenhuma gravação perdida, nenhum erro de banco travado, revisão final sempre igual a 1 + gravações aceitas, também nas tarefas próprias.
- **Custo:** com 64 processos disputando a mesma tarefa, cada gravação aceita precisou em média de 1,4 repetição, e o p99 sobe para ~105 ms. É aceitável para agentes (que gravam a cada minutos), mas mostra que uma tarefa muito compartilhada vira fila.

**Processos mortos (SIGKILL) no meio das gravações:** 16 processos gravando sem parar; metade morta em momento aleatório; 5 sementes na main.
- `PRAGMA integrity_check` = ok nas 5; um processo novo grava em seguida sem erro (revisão sobe 1) nas 5; ~3.400 a 3.600 gravações por corrida.
- **Hipótese descartada:** "um processo morto no meio de uma transação deixa o banco travado ou corrompido". Não aconteceu em nenhuma das 5 corridas.
- **Limite:** sistema de arquivos local do contêiner, não disco de rede; não testei queda de energia (precisaria de máquina física).

## DUET-036 · Compatibilidade: Python 3.12 x 3.13 (compatibilidade)
**Nível:** execução real no host da nuvem. Dados `data/d36/`.
- O pacote declara `requires-python >= 3.11` e lista 3.11 e 3.12 nos classificadores. O host tem 3.11, 3.12 e 3.13; pytest só existe no 3.13.
- **Python 3.12.3 x 3.13.18, main:** os 39 arquivos de teste que não usam pytest (534 testes, via unittest) dão o mesmo resultado nas duas versões: 1 falha e 6 erros, todos os mesmos de ambiente já vistos (pré-voo do piloto com rede e pacote do frontend ausente).
- **Patches desta auditoria no 3.12:** P-C29 + P-C29.1 (agente simulado, 0 erros nos cenários de objetivo parecido), concorrência com 16 processos (0 perdas) e P-U34 (erro sai como JSON, código 2) se comportam igual ao 3.13.
- **Python 3.11: não testado.** A biblioteca `cryptography` do sistema foi compilada para outra versão e quebra na importação com 3.11 (falha do ambiente, não do projeto). Testar exigiria instalar `cryptography` para 3.11, que é dependência listada pelo projeto; isso pede a sua autorização. **Pendência:** compatibilidade 3.11 não verificada nesta campanha.
- alpha.3 continua ausente: compatibilidade com ela não declarada.

## DUET-037 · MCP real por stdio: erros que o agente recebe e segredos gravados (MCP, segurança, usabilidade, tokens)
**Nível:** execução real. Servidor `ai-coordinator-mcp` como processo separado, cliente oficial do SDK `mcp` 2.3.0 (a versão que o `pyproject` exige: `mcp>=2,<3`), por stdio. Scripts `scripts/d37_mcp_stdio.py`, `d37b_stored_secrets.py`, `d37c_mcp_recovery.py`, `d37d_bridge_errors.py`, `s37_scrub_eval.py`; dados `data/d37/`. Os dois agentes do d37c são simulados (código), não agentes de IA reais.

**Linha de base (main 66b1190):** handshake 718 ms; 8 ferramentas; lista de ferramentas com 4.759 bytes; fluxo bootstrap→criar→retomar→checkpoint p50 19,7 ms, p95 22,3 ms. Funciona.

**D37-1 (Média, execução real): o agente não recebe o motivo de nenhum erro previsto.** O SDK `mcp` 2.x trata qualquer exceção que não seja `ToolError` como queda e devolve só `Error executing tool <nome>`. Os 5 enganos medidos (tarefa inexistente, revisão obsoleta, campo desconhecido, projeto inexistente, resumo longo demais) chegam todos assim, com 32 a 38 caracteres. O agente não distingue "releia e tente de novo" (revisão mudou) de "corrija o campo".
- **Efeito medido (d37c, 2 agentes na mesma tarefa, 40 passos cada, 10% dos passos com campo errado, 3 sementes):**

| árvore | agente que só repete quando a mensagem pede | agente que repete tudo até 5 vezes |
|---|---|---|
| main | perde 38–40 de 80 passos (160 chamadas) | perde 9–12 de 80 (264–278 chamadas) |
| main + P-M37 | perde 2–4 de 80 (278–302 chamadas) | perde 9–13 de 80 (270–294 chamadas) |

  Na main, o agente "cuidadoso" perde metade do trabalho, porque nunca vê "Revisao mudou". O agente cego perde menos, mas gasta 65–74% mais chamadas e grava passos com campo errado só por insistência. Com P-M37, o agente cuidadoso passa a ser o melhor dos dois.
- **P-M37 (main):** um decorador `anticipated` envolve as 8 ferramentas: `ValueError`, `KeyError` e `PermissionError` viram `ToolError` com a mensagem passada por `cli.scrub`. Mensagens passam a ter 55 a 88 caracteres e o motivo; o esquema das ferramentas não muda (4.759 bytes, `functools.wraps` preserva a assinatura). Quedas de verdade continuam genéricas.
- **D37-3 (Média, execução real, só alpha.2): a ponte experimental perde os códigos de recusa.** Na alpha.2 a ponte transforma `BridgeError` em `RuntimeError(json com code/message)` de propósito, para o agente ver `invalid_session`, `broker_denied`, `session_budget_exhausted`. Com `mcp` 2.x esse JSON nunca chega: as 5 recusas medidas (sessão inexistente ×3, caminho fora do projeto, cota da sessão esgotada) chegam como `Error executing tool <nome>` (34–41 caracteres). O desenho da ponte já previa o código; o SDK é que o apaga. Com a variante alpha.2 do P-M37, as mesmas chamadas chegam com o código certo (130–237 caracteres) e a chamada bem-sucedida não muda.
- **Variante alpha.2:** o `mcp_server.py` da alpha.2 é diferente (13 ferramentas, 5 da ponte com `meta`), e o patch da main falha em 2 de 5 trechos. A variante envolve as 8 ferramentas comuns como na main e troca `RuntimeError` por `ToolError` nas 2 saídas da ponte.
- **Testes:** `tests/test_pm37_mcp_errors.py` 6/6 em main + P-M37 e alpha.2 + variante; 4 falham na main (controle negativo). `tests/test_pm37_bridge_errors.py` 4/4 na variante; 3 falham na alpha.2. Mutação do P-M37 na main: 4 de 5 mortos; o sobrevivente (tirar o `scrub`) é equivalente hoje, porque nenhuma mensagem prevista alcançável pelas 8 ferramentas repete a entrada do agente (testei com segredo no nome do campo: a mensagem não o ecoa). O `scrub` fica como defesa para mensagens futuras.
- **Suítes completas:** main + P-M37 1223 ok / 8 falhas, as mesmas 8 da main sem patch. alpha.2 + variante 1270 ok / 8, igual à alpha.2 sem patch rodada de novo (`a2_baseline_rerun.txt`, 1270 / 8).
- **Patches:** `patches/P-M37_mcp_anticipated_errors.patch` (main, 90 linhas, sha256 170b0ba2…5e528); `patches/P-M37_alpha2_variant.patch` (alpha.2, 117 linhas, sha256 7ea9d63f…fbf3a).

**D37-2 (Média, execução real, main e alpha.2): credenciais coladas em objetivos e checkpoints ficam gravadas como vieram.** `storage.scrub`, que limpa objetivo, snapshot de checkpoint e eventos antes de gravar, só reconhece chaves `sk-`. Com 8 tipos de credencial falsa, 7 ficaram cruas no banco compartilhado (token GitHub, chave Google, token GitLab, `password=`, Bearer, `usuario:senha@` em URI, chave AWS), tanto no objetivo quanto no snapshot. O pacote já tem uma limpeza mais completa em `cli.scrub`, usada só nas mensagens de erro. O banco é lido por todos os agentes do projeto e entra em `bootstrap`/`resume`, então uma credencial colada uma vez é repetida a outros agentes. Fica como Média e não Alta porque depende do agente ou do usuário colar a credencial no texto. Por o repositório estar público, este achado e o patch ficam só no armazenamento privado.
- **P-S37:** `storage.scrub` passa a usar 7 padrões (os de `cli.scrub` mais chave AWS `AKIA/ASIA`), mantendo o marcador antigo `[REDACTED_SECRET]`. Três ajustes vieram de medir:
  1. o valor nunca inclui barra invertida nem aspas, porque o snapshot é limpo já como texto JSON e uma aspa escapada cortada quebraria o JSON (teste com 3.000 entradas aleatórias: 0 quebras);
  2. a chave aceita prefixo e sufixo (`DB_PASSWORD=`, `aws_secret_access_key=`), que a primeira versão deixava vazar;
  3. depois de `: ` ou ` = ` o valor só é limpo se tiver dígito, e um valor seguido de `(` é chamada de código. Assim "senha: trocar depois do deploy" e `token = self.x.verify(...)` continuam legíveis, enquanto `password=...`, `"..."` entre aspas e `PASSWORD: s3cr3t` são limpos.
- **Medição (24 credenciais falsas em formatos comuns, gravadas dentro de JSON):**

| versão | credenciais que vazam | linhas benignas alteradas (código de src/) | docs .md |
|---|---|---|---|
| main | 23 de 24 | 1 de 26.788 | 0 de 4.502 |
| P-S37 só com os padrões da CLI | 2 de 24 | 28 | 0 |
| P-S37 + chave com prefixo | 0 de 24 | 91 | 0 |
| **P-S37 final** (+ regra do dígito) | **0 de 24** | **56 (0,21%)** | **0** |

- **Custo:** o scrub antigo leva 1,7 µs num snapshot de 4 KB. A versão com 7 padrões levava 450–525 µs; com um teste de substring por padrão antes da regex (0 diferenças de resultado em 40.000 entradas aleatórias), cai para 26 µs em texto comum e 298 µs quando o texto tem `token=`. O fluxo completo de checkpoint pelo MCP leva ~20 ms.
- **Testes:** `tests/test_ps37_storage_scrub.py` 13/13 em main + P-S37 e alpha.2 + P-S37; 10 falham na main. Mutação 9/9 mortos (`data/d37/mutation_ps37.json`). d37b com P-S37: 0 de 8 tipos gravados crus.
- **Patch:** `patches/P-S37_storage_scrub.patch` (49 linhas, sha256 f6e640bd…78b1), aplica sem ajuste na alpha.2. Suítes completas: main + P-S37 1223 ok / 8 falhas e alpha.2 + P-S37 1270 / 8, as mesmas falhas de cada árvore sem patch (`data/suites/ms_ps37.txt`, `a2_ps37.txt`).
- **Limitações:** o que já está gravado no banco não é limpo (precisaria de uma migração, que não fiz); `cli.scrub` e `storage.scrub` continuam duplicados (o ideal é um só módulo, mas isso muda a importação de `cli` e fica para quem integrar); o critério do dígito deixa passar uma senha só de letras escrita como `senha: palavra`, enquanto `senha=palavra` e entre aspas são limpos.

## DUET-038 — despachante adaptativo com processos reais (revisão da própria autoria)

**Aviso de independência:** P-A18 é patch meu (DUET-018). Esta missão ataca trabalho próprio; vale como revisão da própria autoria, não como auditoria independente.

**Hipótese H38:** a reserva por idade (P-A18, age500) que funcionou em simulação de ticks mantém a espera máxima de tarefas pesadas limitada quando as tarefas rodam como processos reais com carga Poisson.

**Experimento:** `scripts/d38_physical_dispatch.py`, horizonte 20 s, 3 vagas, cap de CPU 2, leves 60 ms (Poisson 30/s, prazo +300 ms), pesadas 200 ms a cada 1500±100 ms (prazo +3000 ms), big_threshold=100. Modo `sim` (relógio simulado) e modo `fis` (Pool(4) com processos ocupando CPU de verdade; duração medida: pesada 201 ms, leve 61,3 ms). Sementes 1, 2, 3. Políticas: none, hol1000, age500, age1000. Árvores: ma (main + A-adaptive + P-A18) e ma181 (ma + P-A18.1).

**Resultados (espera máxima de pesada em ms, sementes 1/2/3; nível: execução real em `fis`, simulada em `sim`):**

| Árvore | Política | sim | fis | pesadas nunca iniciadas (fis) |
|---|---|---|---|---|
| ma | none | 3796 / 2493 / 3070 | 3967 / 2778 / 9000 | 2 / 1 / 3 |
| ma | hol1000 | 2347 / 2553 / 3190 | 2649 / 2839 / 3520 | 1 / 1 / 1 |
| ma | age500 (P-A18) | 619 / 614 / 613 | 841 / 1261 / 1192 | 0 |
| ma | age1000 | 1053 / 1053 / 1093 | 1061 / 1176 / 1248 | 0 |
| ma181 | age500 (P-A18.1) | 559 / 554 / 553 | 558 / 561 / 553 | 0 |
| ma181 | age1000 | 1053 / 1053 / 1048 | 1055 / 1062 / 1062 | 0 |

Leves p95 (fis, age500): ma 1350 / 1494 / 2257 ms → ma181 1188 / 1296 / 1985 ms. CPU ociosa reservada (fis, age500): ma 626 / 569 / 470 ms → ma181 203 / 168 / 46 ms. Reservas disparadas por tarefa leve (sim, age500): ma 217 / 201 / 170 → ma181 0 / 0 / 0.

**D38-1 (Média, execução real; autoria própria):** em P-A18, uma tarefa **leve** que envelhece além do limiar (fila acumulada) vira a "mais antiga bloqueada" e prende a reserva de CPU. A pesada que chega depois espera atrás do acúmulo de leves. Em processos reais a espera máxima da pesada subiu de ~615 ms (simulação) para até 1261 ms, e a ociosidade reservada foi 3–10× maior que o necessário. A simulação de ticks escondia parte do efeito (a semente 2 em fis dobrou a espera).

**Correção P-A18.1** (`patches/P-A18.1_heavy_only_reservation.patch`, 15 linhas, sha256 9d0b4af50cfce17599dd624e1b5dc6ed8cbad4b746df883d75e66b2a41b8c059): só pode reservar a tarefa que o guarda de CPU consegue de fato deixar sem vez (`weight(t) > cap - 1`). Resultado em fis: espera máxima 553–561 ms nas 3 sementes (dispersão 8 ms contra 420 ms antes), zero reservas por leves, leves p95 −11% a −13%, ociosidade −67% a −90%. Simulação e física concordam em ma181 (diferença ≤ 8 ms); em ma discordavam em até 648 ms.

**Testes:** `tests/test_pa181_dispatch.py` (3): ma181 3/3; ma 2 falham (controle negativo: pesada que chega após acúmulo espera 2501 ms; leve reserva). Testes do módulo em ma181: 21/21. Suíte completa ma181: 1244 ok / 8 falhas, as mesmas 8 falhas de ma_pa18 (1243 ok / 8). Um teste a mais passou em ma181; provável oscilação de tempo, não investigado.

**Achado secundário D38-2 (Baixa, execução real):** com hol1000, o despachante registra um evento de reserva a cada escolha bloqueada: 12–13 mil eventos em 20 s, até o teto de 100 mil. Risco de inflar log e memória se for ligado ao runtime. Proposta: registrar só a transição liga/desliga da reserva. Sem patch.

**Hipóteses descartadas:** H38 como formulada (P-A18 não mantém a espera limitada sob processos reais com a mesma margem); "hol1000 basta" (deixou 1 pesada nunca iniciada em todas as sementes).

**Limitações:** despachante adaptativo não está ligado ao runtime da main; 4 CPUs compartilhadas no ambiente de nuvem; carga sintética; 3 sementes. Nada disso valida a candidata consolidada.

**Dados:** data/d38/{sim,fis,sim181,fis181}_s{1,2,3}.json; data/suites/ma181.txt.

## DUET-039 · Memória coletiva em escala: busca por texto até 100 mil entradas (frente B, eficiência)

**Ponto de partida:** DUET-025 corrigiu a busca por chave de fato (P-M25) e deixou aberta a busca só por texto, que ainda lê apenas as 1.000 entradas mais novas e ordena empates da mais antiga para a mais nova. `find()` é idêntica em main e alpha.2.

**Hipóteses:** H39a: em escala, a busca por texto perde entradas antigas e devolve versões velhas primeiro. H39b: a busca da main fica mais lenta com o tamanho do projeto mesmo pedindo 20 resultados. H39c: é possível corrigir as duas coisas sem ficar mais lento nas consultas comuns.

**Experimento:** `scripts/d39_find_scale.py`, núcleo de conhecimento real em SQLite na memória, relógio do módulo trocado por um contador (sem empates de horário). Cenários: S1 termo raro numa entrada antiga; S5 termo só na etiqueta; S2 N versões de um mesmo assunto; S3 termo presente em todas as entradas; S4 consulta vazia. Mediana de 7 consultas. **Nível:** execução real do núcleo, determinística nos acertos; tempos são medição física local.

| N entradas | main: S1/S5 achado | main: S2 atual em 1º | main: tempo de qualquer consulta | P-M39: tudo correto | P-M39: S3/S4/S2 | P-M39: S1 (varre tudo) |
|---|---|---|---|---|---|---|
| 1.000 | sim | não | 10,7 ms | sim | 0,47–0,65 ms | 3,0 ms |
| 10.000 | não | não | 22–27 ms | sim | 0,47–0,63 ms | 43 ms |
| 50.000 | não | não | 69–85 ms | sim | 0,50–0,61 ms | 236 ms |
| 100.000 | não | não | 133–163 ms | sim | 0,54–0,65 ms | 524–563 ms |

Na main, S3 e S4 nunca devolvem as 20 mais novas (devolvem as mais antigas da janela) e a versão atual de um assunto nunca vem em primeiro, em nenhum tamanho.

- **D39-1 (Média, execução real):** a busca por texto some com qualquer entrada que tenha mais de 1.000 entradas mais novas no projeto, inclusive quando o termo está só na etiqueta. Um agente comum pode esconder uma decisão de outro escrevendo 1.000 entradas. Confirma em escala a parte de D25-1 que ficou aberta; agora reproduzida até 100 mil entradas.
- **D39-2 (Média, medição física):** a main não tem índice para "mais novas primeiro"; cada busca ordena o projeto inteiro. O custo cresce com o projeto (10,7 → 148 ms de 1 mil para 100 mil entradas) mesmo com limite de 20.
- **D39-3 (Baixa, execução real):** empates de relevância saem da mais antiga para a mais nova; a versão atual de um assunto nunca é a primeira. Já visto em DUET-025; confirmado em todas as escalas.

**Proposta P-M39** (`patches/P-M39_find_paging_index.patch`, 77 linhas, sha256 decf097130cc419475d90d76a691dbc0bbc137ac5c4d915de346619a0c03028e, aplica limpo em main e alpha.2):
1. percorre todas as entradas visíveis em páginas, das mais novas para as mais antigas, sem a janela de 1.000;
2. para assim que já tem `limit` resultados com a relevância máxima possível, porque nada mais antigo pode passar na frente;
3. desempate pela mais nova;
4. filtro barato por substring antes de quebrar o texto em palavras;
5. índice `idx_knowledge_recent (project_id, created_at, id)`.

Sem o índice (variante intermediária, mesmos acertos), a varredura de termo raro custou 1.070 ms com 50 mil entradas, contra 236 ms com o índice: o índice é parte necessária da correção.

**Custo:** consultas comuns ficam até 99,6% mais rápidas (148 → 0,6 ms com 100 mil). Termo raro fica 3,5× mais lento que a main (148 → 524 ms com 100 mil), porque agora lê de verdade o projeto inteiro em vez de devolver nada. Escrita: +23% por captura em banco na memória (mediana de 5: 42,2 → 51,8 µs, `data/d39/capture_cost.txt`); em banco em disco a diferença relativa deve ser menor, não medida. Para projetos acima de ~50 mil entradas, a recomendação é índice de texto (FTS5 está disponível no SQLite 3.45.1 do ambiente); não testado.

**Testes:** `tests/test_pm39_find_window.py` (9): main 7 falham, 2 passam (guardas de regressão: relevância maior vence a mais nova; correspondência parcial mais nova não interrompe a varredura); main + P-M39 9/9; alpha.2 + P-M39 9/9; alpha.2 sem patch 7 falham. Mutação (`scripts/mutate_pm39.py`): 7/7 mortos, incluindo retirar o índice (pego pelo teste do plano de consulta). Suítes completas: main + P-M39 1223 ok / 8 falhas, mesmas falhas da main original; alpha.2 + P-M39 1270 ok / 8, mesmas da alpha.2.

**Limitações:** banco na memória, um processo, conteúdo sintético; a camada de confiança (I1) não entra nesta busca; não verifiquei se a candidata consolidada mantém este código; o horário com resolução de microssegundos e id aleatório deixa a ordem de duas entradas gravadas no mesmo microssegundo indefinida, em main e com o patch.

**Dados:** data/d39/quick_*.json, scale_*.json/log, scale100k_*.json/log, capture_cost.txt, mutation_pm39.json; data/suites/mki_pm39.txt, a2k_pm39.txt.

## DUET-040 · Compensações externas: P-D17 levado ao código real e os ataques de DUET-017 repetidos (frente E; revisão da própria autoria)

**Aviso de independência:** P-D17 foi proposto por mim em DUET-017 como protótipo fora do Core. Aqui ele vira patch real e é atacado por mim; vale como revisão da própria autoria.

**Base:** main 66b1190 + I1-verified + I2-migration + D-reconcile-v2 (árvore `mi`). Patch aplicado em cópia `md`. **Nível:** execução real do ResourceLedger com SQLite e processos reais; destino externo simulado.

**Patch** `patches/P-D17_integrated_external_compensation.patch` (158 linhas, sha256 fe5546963d7866d02ff1bed24a92c2b738a5712ebf1473114ea1c34e80a76c30):
- `external_reconcile.compensate_external`: arrendamento por recurso com ficha de cerca em tabela própria (`external_compensation_lease`, criada sob demanda), tomado com `BEGIN IMMEDIATE`; pergunta ao destino antes de compensar; grava a marca de envio antes de chamar e não reenvia antes de `resend_after_s`; só grava COMPENSATED se a ficha ainda for a vigente. Novos retornos `lease_busy` e `fenced_out`. Parâmetros novos só por nome; dono padrão = processo e thread; arrendamento padrão 30 s.
- `ResourceLedger.confirm_applied`: recusa confirmar a partir de COMPENSATED, COMPENSATION_PENDING ou RETAINED.
- `ResourceLedger.record_intent`: recusa intenção EXTERNAL nova em tarefa com estado `complete`; repetir uma chave já registrada continua devolvendo o registro existente.

**Correção de um achado anterior meu:** em DUET-017 (D17-6) eu marquei a tarefa como `cancelled` direto no banco, mas a API só produz `active`, `complete` e `blocked`. Repeti com `complete`, que é o estado real de tarefa encerrada: a intenção nova também era aceita. A conclusão de D17-6 se mantém; a forma de reproduzir muda.

**Resultados (3 sementes × 120 recursos; S4 com 30; `scripts/d40_pd17_integrated.py`, `data/d40/`):**

| Cenário (por semente) | Referência sem patch | Patch, chamadores sem mudança | Patch, dono e arrendamento explícitos |
|---|---|---|---|
| S2 leitura atrasada + nova tentativa: compensações duplicadas | 120 / 120 / 120 | 0 / 0 / 0 | 0 / 0 / 0 |
| S3 2 reconciliadores pela função: duplicadas / regressões | 1 / 1 | 0 / 0 | 0 / 0 |
| S3b 2 reconciliadores pela API do Store: duplicadas | 2 / 3 / 6 | **2 / 4 / 6** | 0 / 0 / 0 |
| S3c 4 processos pela API do Store: duplicadas | 11 / 18 / 10 | **15 / 16 / 10** | 0 / 0 / 0 |
| S4 queda entre destino e ledger: duplicadas / estado final | 30 / 30 compensados | 0 / 30 pendentes (arrendamento de 30 s ainda vale) | 0 / 30 compensados |
| S5 chamada original chega depois da compensação: efeitos órfãos | 56 / 57 / 66 | 56 / 57 / 66 | 0 (destino com lápide) |
| S6x ACK atrasado desfaz COMPENSATED | 120 | 0 (120 recusados) | 0 |
| S6x intenção nova em tarefa `complete` | aceita | recusada | recusada |
| S1b destino desatualizado mente em 10%: APPLIED errado | 4 / 3 / 7 | 4 / 3 / 7 | 4 / 3 / 7 |

Custo: S2 sem chamadas extras (240 nas três colunas); S3c 0,26 → 0,33 s (+27%) para 120 recursos e 4 processos.

- **D40-1 (Média, execução real):** o Store tem um segundo caminho público (`prepare_resource_compensation` e `apply_resource_compensation_step`, com a chamada ao destino feita pelo chamador entre os dois) que não passa pelo arrendamento. Quem usa esse caminho continua duplicando compensações (S3b, S3c) mesmo com o patch. Para fechar: a preparação devolve a ficha e o passo final exige a ficha vigente, ou o caminho passa a usar `compensate_external`. Não implementado.
- **D40-2 (Baixa, execução real):** com o arrendamento padrão de 30 s, um reinício logo após a queda deixa o recurso pendente até o arrendamento vencer (S4: 30 de 30 pendentes, sem duplicação). É o comportamento seguro, mas quem integra precisa de uma nova tentativa depois do prazo, ou de um arrendamento menor quando o processo anterior sabidamente morreu.
- Continuam fora do alcance do código: S5 exige lápide no destino; S1b exige recibo assinado pelo destino; D17-7 (autorização como booleano) depende de DUET-016.

**Testes:** `tests/test_pd17_integrated.py` (7, sobre o código real, sem a função protótipo): `md` 7/7; `mi` 7 falham (controle negativo). Mutação `scripts/mutate_pd17int.py`: 7/7 mortos (dois sobreviveram na primeira rodada: reenvio sempre e dono padrão compartilhado; acrescentei um destino que demora duas leituras e um teste de dono por thread). Suíte completa `md`: 1254 ok / 2 falhas, as mesmas 2 falhas de ambiente de `mi`.

**Limitações:** destino simulado; janela de reenvio fixa (um processo travado por mais que o arrendamento e a janela pode reenviar; só destino idempotente fecha isso); não testado sobre alpha.2 nem candidata; transação do chamador, quando já aberta, é usada como está e pode não ter trava de escrita.

## DUET-041 · P-D41: arrendamento também no caminho de duas etapas do Store (fecha D40-1; revisão da própria autoria)

**Patch** `patches/P-D41_store_path_lease.patch` (112 linhas, sobre P-D17 integrado; sha256 01eeaaaa9a775aa8206755dcb9b280506258d1f5fffc1544b7099cd39030e516): para recurso EXTERNAL, `Store.prepare_resource_compensation` toma o arrendamento do recurso (recusa com `ResourceLedgerError` se outro dono o tem vigente) e `Store.apply_resource_compensation_step` recusa se outro dono tem o arrendamento vigente e o libera depois de aplicar. Parâmetros novos `owner` e `lease_s` são opcionais; arquivos e outros tipos não mudam. Mesma tabela de arrendamento de P-D17. **Nível:** execução real com processos reais; destino simulado.

| Chamadores sem mudança, pela API do Store (sementes 1/2/3) | P-D17 só | P-D17 + P-D41 |
|---|---|---|
| S3b 2 processos: compensações duplicadas | 2 / 4 / 6 | 0 / 0 / 0 |
| S3c 4 processos: duplicadas | 15 / 16 / 10 | 0 / 0 / 0 |
| S3c: recursos que terminam compensados após uma passada extra | 120 | 120 |
| S3c: tempo | 0,26–0,28 s | 0,26–0,28 s |

Os processos que perdem a disputa recebem a recusa (1 a 12 por processo, `data/d40/pd41_unchanged_S3_s*.json`) e a passada seguinte encontra o recurso já compensado.

**Testes:** `tests/test_pd41_store_path.py` (4): com P-D41 4/4; só com P-D17 4 falham (um deles porque o parâmetro `owner` não existe). Os 7 testes de P-D17 continuam 7/7. Mutação `scripts/mutate_pd41.py`: 4/4 mortos (a retirada da liberação sobreviveu na 1ª rodada; acrescentei a verificação de que um segundo `apply` depois de compensado devolve COMPENSATED). Suíte completa: 1254 ok / 2 falhas, as mesmas de `mi`.

**Limitação que fica:** neste caminho é o chamador quem chama o destino entre as duas etapas. Se ele morrer depois de chamar o destino e antes de aplicar, quem retomar depois do prazo do arrendamento chama o destino de novo, a menos que pergunte antes. O Store não consegue fazer essa pergunta por ele; a recomendação é usar `compensate_external` para EXTERNAL ou exigir destino idempotente.

## DUET-042 · Ferramentas de leitura do broker: troca de caminho depois da validação (frente A, segurança; material privado, não publicar)

**Hipótese:** `validate_contained_path` valida o caminho, mas as ferramentas abrem o arquivo depois pelo nome, seguindo links. Um worker que escreve na própria sandbox pode trocar um diretório por um link entre a validação e a abertura e fazer o broker (que roda com os direitos do coordenador) ler fora da sandbox.

**Bases:** main 66b1190 e alpha.2 89f3b4f (ambas afetadas). Scripts: `scripts/s42_path_containment.py` (12 casos + corrida), `s42b_broker_e2e.py` (caminho real `ToolBroker.execute` com token, política e auditoria), `s42c_landlock_worker.py` (o processo que troca é um filho real confinado pelo próprio `LinuxLandlockController` do projeto), `s42d_read_memory.py`.

| Experimento | main | alpha.2 | alpha.2 + P-S42 | main + P-S42 |
|---|---|---|---|---|
| 10 casos estáticos (.., absoluto, NUL, links para fora e para o privado) | 10/10 recusados ou corretos | 10/10 | 10/10 | 10/10 |
| Hard link para arquivo de fora / do diretório privado | lido / lido | lido / lido | recusado / recusado | recusado / recusado |
| Corrida de troca, 2000 leituras: conteúdo de fora / privado | 261 / 245 | 248 / 304 | 0 / 0 | 0 / 0 |
| `execute` real, troca para o diretório do coordenador (1000 e 2000 chamadas) | — | 102 e 192 vazamentos, auditoria "completed" | 0 | — |
| Filho confinado por Landlock lendo `auth/supervisor.key` (5000 chamadas) | 19 vazamentos | 8/1500 e 17/5000 | 0 | 0 |
| `list_dir` mostra tamanho do alvo de um link | sim | sim | não | não |
| Arquivo esparso de 512 MiB: memória extra do processo | 512 MiB | 0 | 0 | 0 |

**Controle negativo:** o mesmo filho confinado não consegue ler `auth/supervisor.key` diretamente (`PermissionError`). Só pelo broker.

**Descobertas:**
- **D42-1 Alta** (execução real, medição física em Linux com Landlock): um worker confinado lê arquivos do coordenador, inclusive a chave do supervisor e o banco `coordination.sqlite`, trocando um diretório da própria sandbox por um link durante as chamadas de leitura. Cerca de 1 em 10 chamadas na corrida simples; com Landlock, 8 a 19 em alguns milhares, em menos de 1,5 s. A auditoria registra as leituras vazadas como normais. Um token forjado com a chave roubada foi recusado porque o broker exige o registro do token no banco, então o impacto demonstrado é de confidencialidade, não de autorização. Seria Crítica se algum caminho ao alcance do worker aceitar a chave do supervisor; não encontrei nenhum neste experimento.
- **D42-2 Média** (execução real como root): hard links na raiz do worker contornam a contenção e a proteção do diretório privado, em `read_file` e em `search`. Usuário comum no Linux com `protected_hardlinks=1` só consegue ligar arquivos que pode ler e escrever, o que reduz o alcance; no Windows não testei.
- **D42-3 Baixa:** `list_dir` segue links ao dar tamanho e tipo, revelando metadados de arquivos de fora.
- **D42-4 Média, só main:** `read_file` carrega o arquivo inteiro antes de cortar em `max_bytes`; um arquivo esparso (sem custo de disco) faz o coordenador alocar o tamanho todo. alpha.2 já lê só o limite.

**Correção proposta P-S42** (`patches/P-S42_contained_open.patch` para alpha.2, 150 linhas, sha256 b50e06ade361ec7ed2182a794f00e23c41cdb22a57238ffbd7176bb7870b35ce; `patches/P-S42_main_variant.patch`, 127 linhas, sha256 59a7b64daa2050ab127bde0b99cea3ca386d2fb724785c451abd3ecaa856bb2c): depois da validação, o arquivo é reaberto andando a partir da raiz, um componente por vez, com `O_NOFOLLOW` (diretórios e arquivo final), e o descritor é que é lido. Recusa diretório com o mesmo dispositivo e inode do diretório privado, recusa se o diretório privado sumiu (foi movido), recusa arquivo com mais de um nome quando a raiz é a sandbox do worker (na raiz do projeto continua permitido, por compatibilidade com ferramentas que criam hard links). `search` abre cada arquivo do mesmo jeito; `list_dir` lista pelo descritor e não segue links nos metadados. Windows mantém o comportamento anterior (não testado, pendência).

**Testes** `tests/test_ps42_contained_open.py` (14): alpha.2 + P-S42 14/14; alpha.2 12 falham; main + P-S42 10 passam e 3 pulam (ferramentas que main não tem); main 8 falham. As trocas são injetadas de forma determinística logo depois da validação, sem depender de sorte na corrida. Mutação `scripts/mutate_ps42.py`: 9/9 mortos. Na 1ª rodada sobreviveram a retirada do `O_NOFOLLOW` do arquivo final e a do teste de inode; acrescentei a troca do próprio arquivo, a mudança do diretório privado para o lugar de um diretório validado (isso revelou um furo no patch: com o diretório privado movido, o teste de inode não tinha com o que comparar; agora recusa) e um ponto de montagem do diretório privado dentro da árvore. **Suítes completas:** alpha.2 + P-S42 1270 ok / 8 falhas e main + P-S42 1223 / 8, os mesmos conjuntos de falhas das bases. Uma rodada da suíte de main + P-S42 foi descartada porque editei a árvore durante a execução (`data/suites/ms42_ps42_INVALID_edited_mid_run.txt`); repeti depois.

**Nível de evidência:** execução real e medição física (Linux, kernel 6.18, Landlock ativo, processos reais). Não é homologação; Windows (AppContainer, junções) e macOS ficam sem teste.

**Relação com DUET-016:** lá o worker com a mesma conta do SO lia a chave do supervisor diretamente, e a recomendação foi isolar o worker em outra conta ou sandbox do SO. D42-1 mostra que esse isolamento sozinho não basta enquanto o broker seguir links trocados: com Landlock ativo a chave saiu pelo broker. As duas correções se complementam.

## DUET-043 · Caixa de correio do broker: o worker consegue fazer o broker gravar fora da sandbox? (frente A, segurança; resultado negativo)

**Hipótese** (derivada de D42-1): se a leitura segue links trocados, a gravação das respostas em `.broker/responses`, numa pasta controlada pelo worker, também poderia ser desviada para fora.

**Experimento** `scripts/s43_mailbox_write.py` e `s43b_mailbox_broker_swap.py`, `process_mailbox` real com token real, em main e alpha.2: nome da resposta pré-colocado como link simbólico e como hard link para um arquivo de fora; arquivo de requisição que é link para um arquivo do coordenador; 300 ciclos com troca contínua de `.broker/responses` e, noutra rodada, do próprio `.broker` por link para uma pasta de fora.

| | main | alpha.2 |
|---|---|---|
| Arquivo de fora alterado (link simbólico / hard link no nome da resposta) | não / não | não / não |
| Requisição que é link | recusada (SymlinkSecurityViolation) | recusada |
| Arquivos gravados fora, troca de `responses` (300 ciclos) | 0 (1 ciclo recusado) | 0 (4 recusados) |
| Arquivos gravados fora, troca de `.broker` (300 ciclos) | 0 (78 recusados) | 0 (87 recusados) |

**Conclusão:** hipótese descartada. No POSIX a gravação desce por descritores a partir da raiz fixada, com `O_NOFOLLOW`, `O_EXCL` e `os.replace` relativo ao descritor; o hard link só é substituído pelo nome, sem escrita no arquivo de fora. O mesmo cuidado é o que P-S42 leva para as ferramentas de leitura. Os ciclos recusados durante a troca aparecem como `FileSandboxSecurityError` e a requisição volta na próxima passada, sem perda. **Nível:** execução real, Linux. Windows não testado.

## DUET-044 · Compatibilidade com Python 3.11 sem instalar nada (dimensão compatibilidade; reduz a pendência de DUET-036)

**Método:** o host tem Python 3.11, mas sem pytest e com a `cryptography` do sistema quebrada para 3.11 (pânico do pyo3 ao importar, falha do ambiente). Em vez de instalar pacotes, usei o pytest 9.1.1 do 3.13 por caminho (`/tmp/py311shim` com links para os módulos puros pytest, pluggy, iniconfig, packaging, pygments). Nada foi instalado. Suítes de main e alpha.2 com `--continue-on-collection-errors` e saída JUnit, classificadas por `scripts/classify_junit.py`. Também compilei todos os módulos de `src` com o analisador do 3.11.

| Python 3.11.x | main | alpha.2 |
|---|---|---|
| Testes que passaram | 694 | 695 |
| Falhas causadas pelo ambiente (cryptography / mcp ausente) | 202 | 212 |
| Outras falhas | 8 | 8 |
| Módulos de `src` que não compilam no 3.11 | 0 de 43 | 0 de 44 |

Das 8 outras falhas, 2 são as mesmas que falham no 3.13 (`test_runtime_probe_isolated_from_host_pollution`, `test_01_frontend_bundle_artifacts_present`). As 6 restantes sobem processos filhos (servidor IPC, cofre, migração de preferências); conferi o primeiro caso e o filho morre ao importar `cryptography`, de novo o ambiente.

**Conclusão:** nenhuma incompatibilidade própria do 3.11 nos cerca de 52% de testes que conseguiram rodar e em nenhum módulo do código-fonte. A parte que depende de `cryptography` (cofre, manifestos assinados, oráculo de invariantes, IPC) continua sem verificação no 3.11. **Nível:** execução real parcial. **Pendência reduzida, não fechada:** para fechar, instalar `cryptography` para 3.11 num ambiente isolado, o que pede sua autorização.

## DUET-045 · Índice de texto completo para a busca da memória (frente B, memória coletiva; resolve o custo deixado por DUET-039)

**Hipótese H45:** com P-M39 a busca ficou correta, mas um termo raro e antigo obriga a ler todas as entradas (550–600 ms com 100 mil). Um índice FTS5 do SQLite usado só para escolher candidatos, mantendo a pontuação em Python como juiz final, deve tornar o termo raro barato sem mudar nenhum resultado.

**Protótipo P-M45** (`patches/P-M45_fts_candidates.patch`, sobre main + P-M39, 117 linhas, sha256 a546c81fbd46bf74f0cf1b9d41c8add9b2f51c8e1f82ffa62d9ff367dbc0fd54):
- Tabela `knowledge_fts` sem conteúdo próprio (fts5, `contentless_delete=1`, tokenizador unicode61 sem remover acentos e com `_` dentro da palavra), mantida por gatilhos de inserção, atualização e remoção; texto = conteúdo + etiquetas.
- Banco criado antes do índice: na primeira abertura as linhas existentes são indexadas (backfill).
- Na busca, conta até 2000 candidatos. Abaixo disso, lê só as linhas candidatas e ordena. Acima, segue a paginação do P-M39 do mais novo para o mais antigo; se depois de 4000 linhas ainda não terminou (termo frequente concentrado no passado), passa a restringir pelas candidatas.

**Erro encontrado pela comparação diferencial e corrigido:** a 1ª versão só usava o índice quando a consulta era toda ASCII. A comparação com a versão sem índice (mesmo corpus e mesmas consultas, com sementes) achou 92 consultas com resultado diferente em 1800: o Python dobra "ß" para "ss", "ﬁ" para "fi", "İ" para "i̇", e o índice não. Correção: toda linha que tem algum caractere fora de ASCII e das letras do Latin-1 usadas em português (exclui ß, µ, ª, º, ×, ÷) recebe uma palavra marcadora e entra sempre como candidata. Para os 188 caracteres considerados seguros, conferi um por um que o índice e o Python separam e dobram as palavras do mesmo jeito: 0 diferenças.

**Resultados** (`data/d45`, mesma máquina, mesma sessão, main + P-M39 = sem índice):

| Com 100 mil entradas | sem índice | com P-M45 |
|---|---|---|
| Termo raro e antigo | 586 ms | 0,11 ms |
| Termo raro só na etiqueta | 604 ms | 0,09 ms |
| Termo comum (20 mais novas) | 0,71 ms | 0,76 ms |
| Consulta vazia | 0,72 ms | 0,59 ms |
| Gravação de uma entrada | 69 µs | 111 µs (+60%) |
| Com 10 mil: gravação | 51 µs | 85 µs (+66%) |

Pior caso, 50 mil entradas, termo presente só num bloco antigo de M entradas: M=2500 236 → 57 ms; M=10000 194 → 78 ms; M=40000 75 → 81 ms (8% pior). Termo espalhado em 1999 entradas: 4,5 ms. Todas as respostas corretas.

**Comparação diferencial** (`scripts/d45_differential.py`, `data/d45/diff`): 12 corpora com sementes diferentes, 3600 consultas e cerca de 117 mil resultados comparados um a um com a versão sem índice: 0 diferenças. Metade dos corpora tem palavras difíceis em excesso (ligaduras, ß, turco, grego, japonês, emoji, acentos decompostos) e a outra metade é 97% português comum, onde o índice de fato exclui de 70% a 87% das linhas; em cada metade, 3 corpora rodam com o limite baixado para 50 ou 100, para exercitar o caminho de termo frequente e a troca adiada.

**Testes** `tests/test_pm45_fts_find.py` (13): com P-M45 13/13; sem o índice, 7 passam e 6 são pulados (os de comportamento valem nas duas versões). Mutação `scripts/mutate_pm45.py`: 6 de 6 mutantes que mudam resultado foram mortos (marcador fora da consulta, marcador fora das linhas, sem backfill, sem gatilho de atualização, linhas sem etiquetas, troca adiada sem parâmetro). Outros 6 sobreviveram e são equivalentes, mudam só desempenho ou espaço: sempre restringir, nunca trocar, sem gatilho de remoção, `_` fora da palavra, remover acentos e a checagem extra da consulta (só ASCII). Isso confirma que o índice nunca decide um resultado sozinho. **Suíte completa** main + P-M39 + P-M45: 1223 ok / 8 falhas, o mesmo conjunto de falhas da base.

**Resultados negativos e limitações:**
- Gravação 60–66% mais cara (cerca de +35–40 µs por entrada).
- Quem escreve muito fora do conjunto seguro (outras línguas, emoji) perde o ganho, porque essas linhas são sempre candidatas; continua correto.
- Termo frequente com o bloco inteiro no passado continua na casa de 60–80 ms com 50 mil entradas; o tempo restante é decodificar JSON em Python, não SQL.
- `Connection.iterdump()` do Python falha com tabelas FTS5 ("no such table"); o projeto não usa, mas ferramentas externas de exportação podem usar. A cópia pela API de backup e o VACUUM preservaram os rowids no SQLite 3.45 (0 de 667 trocados); a documentação do SQLite não garante isso em toda versão.
- `contentless_delete` exige SQLite 3.43 ou mais novo; Pythons de distribuições antigas trazem SQLite anterior. Esta é a pendência de compatibilidade mais séria.

**Nível de evidência:** execução real e medição física, um host Linux, SQLite 3.45.1. Não é homologação. **Recomendação:** integrar P-M39 primeiro; P-M45 só depois de decidir a versão mínima do SQLite e se o custo de gravação é aceitável.

## DUET-046 · Aprovação humana no broker e tamanho das requisições (frente A, segurança e autoridade humana; material privado, não publicar)

**Hipóteses:** H46a, a aprovação de uma operação pelo supervisor libera a execução dessa operação; H46b, uma ferramenta que exige aprovação respeita o limite de tamanho de parâmetros; H46c, a caixa de correio limita o tamanho do que lê do worker.

**Experimento** `scripts/s46_approvals.py` (broker real, tokens reais, main e alpha.2; parte C num processo filho medindo o pico de memória pelo VmHWM):

| | main | alpha.2 | com P-A46 (main e alpha.2) |
|---|---|---|---|
| Ferramenta com aprovação e manipulador real: execuções depois de aprovar | 0 | 0 | 1 (só a chamada aprovada) |
| Repetir a chamada aprovada | pede outra aprovação | pede outra aprovação | pede outra aprovação (uso único) |
| Mesmo pedido com outros parâmetros ou outra execução (run) | pede aprovação | pede aprovação | pede aprovação |
| Aprovações guardadas com prazo de validade | não | não | 1 hora |
| 60 pedidos diferentes da mesma tarefa: pendentes guardados | 64 (sem limite) | 64 | 20 (os outros 43 recusados) |
| 50 chamadas com parâmetros de 8 MiB (limite declarado 64 KiB): memória retida | 400 MiB | 400 MiB | 0,1 MiB (recusadas) |
| Arquivo de requisição esparso de 256 MiB (4 KiB de disco, token inválido): pico de memória do coordenador | 512 MiB | 512 MiB | 0,7–0,9 MiB |
| O mesmo com 1 GiB | — | 2 GiB | — |

**Descobertas:**
- **D46-1 Média (main e alpha.2):** o fluxo de aprovação humana não tem saída. `approve_request` marca "approved", mas nada no código lê essa marca; repetir a chamada gera outro pedido. O teste existente (`test_09_human_approval_required_workflow`) só confere a marca e afirma no nome que a aprovação libera a operação. Hoje a única ferramenta embutida com aprovação (`mutate_checkpoint`) nunca executa de qualquer jeito, então o impacto atual é funcional; qualquer ferramenta nova com aprovação ficaria travada.
- **D46-2 Média:** os parâmetros são guardados na memória do broker antes da checagem de tamanho, sem prazo, sem limpeza e sem teto; com um token de 50 chamadas, 400 MiB retidos; cada token novo soma mais.
- **D46-3 Média:** a caixa de correio lê o arquivo de requisição inteiro e o converte para texto antes de olhar o token; um arquivo esparso custa quase nada de disco ao worker e o dobro do tamanho em memória ao coordenador. Num host de 16 GiB, um arquivo esparso de 8 GiB bastaria para derrubar o coordenador (não executei, para não derrubar a máquina de teste).

**Correção proposta P-A46** (`patches/P-A46_approvals_mailbox_alpha2.patch`, 153 linhas, sha256 17af5ee4eccac851378c4d1f1e74f973252d657f1a2de28938bc3d98b145ccf0; `patches/P-A46_approvals_mailbox_main.patch`, 153 linhas, sha256 7c84d6c61b84aa8da9043c44318a58e5d8788a789dd7ae3f3487b7cf86a08c43; gerados por `scripts/apply_pa46.py`):
- A caixa de correio lê no máximo 1 MiB + 1 byte e recusa o que passar (`MailboxRequestTooLargeError`), também no caminho do Windows.
- Parâmetros acima do limite da ferramenta são recusados antes de virar pedido de aprovação.
- Cada pedido guarda um resumo SHA-256 da ferramenta com os parâmetros, vale 1 hora e cada tarefa tem no máximo 20 pendentes.
- Uma aprovação só vale para a mesma tarefa, a mesma execução (run), a mesma ferramenta e exatamente os mesmos parâmetros, é gasta na primeira execução e depois apagada. Só um pedido pendente e dentro do prazo pode ser aprovado, uma vez.

**Decisão sua:** passar a executar a chamada aprovada muda o comportamento do broker. Os valores de 1 MiB, 1 hora e 20 pendentes são escolhas minhas e precisam da sua confirmação. A verificação de identidade continua sendo a chave do supervisor; a aprovação por chave fora da conta dos agentes segue a recomendação de DUET-016.

**Testes** `tests/test_pa46_approvals_mailbox.py` (10): com P-A46 10/10 em main e alpha.2; sem o patch 6 falham e 4 passam (chave errada, desconhecido, requisição normal e o vínculo com parâmetros, que já "passa" porque nada executa). Mutação `scripts/mutate_pa46.py`: 10/10 mortos (leitura sem teto, sem recusa, sem vínculo com parâmetros, sem vínculo com a execução, aprovação não gasta, sem prazo, sem teto por tarefa, parâmetros grandes guardados, reaprovar, gastar pedido ainda pendente).

**Nível de evidência:** execução real no broker e medição física da memória (Linux). Fluxo humano simulado pela chamada `approve_request`; não houve pessoa real aprovando. Windows sem teste.

**Suítes completas:** alpha.2 + P-A46 1270 ok / 8 falhas e main + P-A46 1223 / 8, os mesmos conjuntos de falhas das bases.

## DUET-047 · Facilidade de uso: o agente segue o SKILL.md ao pé da letra (dimensão facilidade de uso; complementa DUET-034)

**Hipótese H47:** um agente que só lê o SKILL.md erra o formato do checkpoint, e o erro não ensina o formato certo. **Confirmada**, severidade **Baixa**, igual em main e alpha.2.

**Experimento** (`scripts/w47_skill_walkthrough.py`, dados em `data/d47/main.json`, `alpha2.json`, `mu47.json`): ciclo bootstrap → new → resume → checkpoint → plan → bootstrap, com palpites de JSON plausíveis para quem lê só a linha 4 do SKILL.md ("Grave progresso com checkpoint").

| | main | alpha.2 | main + P-U47 |
|---|---|---|---|
| Tentativas até o checkpoint dar certo (`progress`, `notes`, `summary`) | 3 | 3 | 3 (mesmos palpites, mas o 1º erro já diz o que usar) |
| Mensagem do erro de campo desconhecido | "Checkpoint possui campos desconhecidos" | igual | "…campos desconhecidos: progress. Campos aceitos: changed_files, checks, decisions, next_step, pending, summary" |
| SKILL.md diz quais campos existem | não | não | sim (3 cópias) |
| Saída do ciclo: caracteres gastos em erros | 1880 de 4451 (42%) | igual | o erro ainda vem como traceback do Python (P-U34 resolve isso) |

**Descobertas:**
- **D47-1 Baixa:** o SKILL.md manda gravar checkpoint mas não diz o formato; o erro não cita o campo errado nem os aceitos. Um agente cuidadoso deduz os nomes pelo `resume`, mas paga cerca de 700 caracteres de traceback por palpite errado.
- **D47-2 Baixa (repete D34):** `plan --category codigo` e os erros de checkpoint saem como traceback do Python; os subcomandos não têm textos de ajuda. Já coberto por P-U34 e D34-2; não abri correção nova.

**Correção proposta P-U47** (`patches/P-U47_checkpoint_guidance.patch`, 52 linhas, sha256 84e35021828a6fb0c21063244aa151c6a58bd85a7ae15758a3cbd270a26eb41b, sobre main):
- `storage.checkpoint`: JSON que não é objeto e campo desconhecido viram mensagens que citam o campo errado e listam os aceitos.
- SKILL.md (skills/ai-coordinator e as cópias dos plugins claude-code e opencode), passo 4: explica que o JSON traz só os campos que mudaram, quais são textos e quais são listas, e que é preciso reler a tarefa se a revisão mudou.
- Nenhum comportamento muda para checkpoints válidos. Combina com P-U34 para que o erro chegue ao agente como uma linha curta.

**Testes** `tests/test_pu47_checkpoint_guidance.py` (6): com P-U47 6/6; sem o patch 5 falham e 1 passa (checkpoint válido continua igual). Suíte completa main + P-U47 1223 ok / 8 falhas, o mesmo conjunto da base (`data/suites/mu47_pu47.txt`).

**Nível de evidência:** execução real da CLI e simulação do comportamento do agente (palpites roteirizados, sem agente real e sem modelo pago).

## DUET-048 · Estabilidade: disco cheio, queda na criação das credenciais e banco corrompido (dimensão estabilidade; seção com material privado)

**Hipótese H48:** disco cheio ou queda do processo durante a primeira abertura deixa as credenciais do supervisor vazias ou pela metade, e a abertura seguinte ou trava ou aceita esse estado. **Confirmada**, igual em main e alpha.2.

**Experimentos** (dados em `data/d48`):
- Parte A, medição física (`scripts/s48_diskfull.py`, root, tmpfs de 2 MiB): primeira abertura com 300 a 700 KiB livres, de 4 em 4 KiB (103 níveis); depois libera o espaço e abre de novo. Segunda etapa: tarefa criada, disco enchido de dentro do processo, 3 checkpoints, espaço liberado, reabertura com `PRAGMA integrity_check`.
- Parte B, simulação dos estados que uma queda deixa (`scripts/s48_credentials.py`): 6 combinações de `supervisor.secret` e `supervisor.key` vazios ou ausentes.
- Parte C (`scripts/s48_corrupt.py`): banco com 40 tarefas, 4 tipos de dano (cabeçalho zerado, arquivo pela metade, 8 páginas aleatórias, 1 byte trocado em 20 páginas).

| | main | alpha.2 | com P-E48 (main e alpha.2) |
|---|---|---|---|
| Níveis de espaço livre em que a 1ª abertura deixa credencial vazia | 2 de 103 (janela de ~8 KiB) | igual (mesmo código) | 0 |
| Depois de liberar o espaço, o coordenador volta a abrir | não, nunca mais (FileExistsError ou "supervisor_key obrigatoria") | não | sim, nos 103 níveis |
| Erro que quem chamou recebe no disco cheio | "Bad file descriptor" (esconde o disco cheio) | igual | "No space left on device" |
| Estados de queda simulados que travam sem explicar o reparo | 4 de 5 | 4 de 5 | 0 (5 de 5 recusados com instrução de reparo) |
| Segredo vazio com chave válida | aceito em silêncio | aceito | recusado |
| Checkpoint com disco cheio | erro limpo, revisão não avança, banco íntegro, volta ao liberar | (mesmo código) | igual |
| Banco corrompido (4 tipos) | recusa abrir nos 4 | — | igual |
| Custo da 1ª abertura (mediana de 30, 2 rodadas) | 6,4–6,6 ms | — | 7,7 ms (+1,1–1,3 ms pelo fsync) |
| Custo de reabrir | 1,56–1,62 ms | — | 1,64–1,67 ms |

**Descobertas:**
- **D48-1 Média (estabilidade):** o arquivo de credencial é criado antes de ser gravado e nada é sincronizado. Disco cheio no momento certo (medido) ou queda entre criar e gravar (simulado) deixa `supervisor.secret` com 0 bytes ou `supervisor.key` vazio. Daí em diante o coordenador não abre mais, mesmo com espaço livre, e a mensagem não diz o que fazer.
- **D48-2 Baixa:** em caso de erro na gravação, o descritor é fechado duas vezes; o "No space left on device" vira "Bad file descriptor" e esconde a causa.
- **D48-3 Média (segurança, privada):** um `supervisor.secret` vazio ao lado de uma chave válida é aceito sem aviso. O oráculo de invariantes passa a usar uma chave HMAC vazia, então qualquer processo consegue gerar a prova de que um invariante passou. O workspace humano troca o segredo vazio por um aleatório a cada início, e as sessões humanas perdem a validade a cada reinício. Esse estado não sai do caminho normal de gravação (o segredo é gravado antes da chave); exige dano externo ou queda com reordenação de gravações no disco. Não publicar enquanto o repositório estiver público.
- **D48-4 Baixa:** não há cópia de segurança nem comando de exportação do banco de coordenação; um banco corrompido falha fechado (bom), mas todo o estado se perde e a mensagem ("database disk image is malformed") não orienta a recuperação. Com o disco 100% cheio, nem a leitura (`resume`) abre, porque o modo WAL precisa criar arquivos. Fica como recomendação; não fiz patch.

**Resultados positivos:** checkpoint com disco cheio falha sem estragar nada (revisão continua 1, `integrity_check` ok, o próximo checkpoint depois de liberar dá certo na mesma conexão); banco corrompido nunca é lido como se estivesse certo.

**Correção proposta P-E48** (`patches/P-E48_credentials_main.patch`, 155 linhas, sha256 ad2bd66a551ac9c149b4d6f45c6f77188c8d1ee56b3dd942a98935e19334108b; `patches/P-E48_credentials_alpha2.patch`, 155 linhas, sha256 f4a2e91fff56c8edec400a0407d59fe9000a284df2c77841509ae2d0d2b71769; gerados por `scripts/apply_pe48.py`):
- Cada credencial é gravada inteira num temporário 0600 do mesmo diretório, sincronizada, e só então publicada com `os.link`, que nunca sobrescreve. Os dois arquivos são preparados antes de publicar qualquer um, então disco cheio não deixa par pela metade.
- O erro original chega a quem chamou; temporários que sobraram de uma tentativa interrompida são apagados na abertura seguinte.
- Ao abrir: só um dos dois arquivos, segredo com menos de 32 bytes ou chave vazia viram `CredentialStateError`, com a instrução de apagar os dois se a instalação nunca abriu até o fim, ou restaurar do backup se já estava em uso. Não regenero credenciais sozinho, porque isso invalidaria assinaturas existentes sem ninguém saber.
- Janela que sobra: uma queda exatamente entre as duas publicações deixa só o segredo; o resultado é a mensagem de reparo, não credencial inválida aceita.

**Testes** `tests/test_pe48_credentials.py` (13): com P-E48 13/13 em main e alpha.2; sem o patch 9 falham, 2 passam e 2 são pulados. Mutação `scripts/mutate_pe48.py`: 9 de 11 mortos; os 2 que sobrevivem são equivalentes nos testes: tirar a conferência prévia de existência (o `os.link` já recusa) e tirar o `fsync` (só uma queda de energia real mostraria).

**Suítes completas:** main + P-E48 1223 ok / 8 falhas e alpha.2 + P-E48 1270 / 8, os mesmos conjuntos de falhas das bases (`data/suites/me48_pe48.txt`, `a2e48_pe48.txt`).

**Nível de evidência:** medição física do disco cheio (tmpfs real no Linux, processo real); queda simulada pelos arquivos que ela deixaria (não cortei energia); dano ao banco por bytes alterados. Windows e macOS sem teste.

## DUET-049 · Tokens: quanto da saída da CLI é só formatação (dimensão eficiência de tokens, sem inferência)

**Hipótese H49:** a CLI imprime JSON indentado com 2 espaços para todo mundo; quando quem lê é um agente, parte relevante dos tokens é só espaço e quebra de linha. **Confirmada.**

**Experimento** (`scripts/t49_output_format.py`, dados em `data/d49`): 10 tarefas com checkpoints realistas em português; os comandos de um ciclo de sessão (bootstrap, context, resume, routes, plan, new, checkpoint) rodados pela CLI real; a mesma saída recalculada em JSON compacto e em JSON compacto sem campos vazios. Tokens são **estimativas** por dois métodos, sem tokenizador de provedor: bytes/4 e peças de pré-tokenização no estilo BPE (palavra, número, pontuação; cada sequência de espaços conta 1).

| Ciclo de sessão (7 comandos) | main hoje (indentado) | compacto | compacto sem campos vazios |
|---|---|---|---|
| Bytes | 16.394 | 12.991 (−20,8%) | 12.018 (−26,7%) |
| Tokens estimados por bytes/4 | 4.096 | 3.244 (−20,8%) | 3.001 (−26,7%) |
| Tokens estimados por peças | 3.976 | 2.771 (−30,3%) | 2.563 (−35,5%) |

Por comando, em peças: routes −46,6%, plan −44,6%, new −29,9%, context −25,2%, bootstrap −24,6%, resume −19,5%, checkpoint −18,2%. alpha.2 dá os mesmos números (diferença de 23 peças no total).

**Descobertas:**
- **D49-1 Baixa (tokens):** a saída para agentes gasta cerca de 21% (bytes) a 30% (peças) só em indentação. Uma única função (`emit`) produz toda a saída JSON da CLI, então a correção é pequena.
- **D49-2 Baixa (tokens, recomendação sem patch):** `checkpoint` devolve a tarefa inteira, incluindo o snapshot que o agente acabou de mandar: 3.076 bytes compactos num checkpoint típico, contra 96 bytes se devolvesse só id, revisão, status e horário. Mudar isso altera o contrato da API; fica como decisão sua.

**Correção proposta P-T49** (`patches/P-T49_compact_output.patch`, 28 linhas, sha256 c80493fa9d6e30fbc9872515ad05eb91f6f6b14a0d62e99feadcbb388ae26b9e): JSON compacto quando a saída vai para um pipe (como os agentes chamam a CLI) e indentado no terminal; `AI_COORDINATOR_OUTPUT=compact|pretty` fixa o formato. O conteúdo do JSON não muda. O plugin do opencode já lê com `JSON.parse(stdout)`, que aceita os dois formatos. Com o patch, o ciclo medido por pipe cai de 16.394 para 12.998 bytes (`data/d49/mt49_pipe.json`). **Decisão sua:** trocar o formato padrão quando não há terminal muda o que scripts de linha (grep, sed) veem.

**Testes** `tests/test_pt49_output_format.py` (4, com terminal real via pty): com P-T49 4/4; sem o patch 2 falham e 2 passam (terminal indentado e leitura do JSON, que já funcionavam). Suíte completa main + P-T49 1223 ok / 8 falhas, o mesmo conjunto da base (`data/suites/mt49_pt49.txt`).

**Nível de evidência:** execução real da CLI; tokens estimados (não é contagem de provedor; sem chamada paga). O ganho real em tokens depende do tokenizador do agente.

## DUET-050 — Tokens no transporte MCP (frente F/C, Baixa)

**Hipótese.** As respostas das ferramentas MCP repetem o desperdício do CLI (DUET-049): JSON indentado no texto que vai ao modelo.

**Experimento.** `scripts/t50_mcp_payload.py` sobe o servidor real (`ai-coordinator mcp`) por stdio com o cliente do SDK mcp 2.3.0 e chama 6 ferramentas (bootstrap_project, list_active_tasks com 10 tarefas, resume_task, list_routes, plan_worker, save_checkpoint). Conta "pieces" (pré-tokenizador estilo BPE, sem tokenizador real; ver DUET-049). Nível: medição física local (processo real, transporte real), sem modelo.

**Resultado (main 66b1190).**
- O texto de toda resposta é JSON com `indent=2` (vem do SDK: `pydantic_core.to_json(indent=2)` em `_convert_to_content`).
- `structuredContent` repete o mesmo conteúdo do texto em 5 de 6 ferramentas.
- `list_active_tasks` devolve 10 blocos de texto separados (um por tarefa).
- Texto total das 6 chamadas: 3718 pieces; o mesmo conteúdo compacto: 2745; structuredContent: 2611.
- alpha.2 (89f3b4f): 3717 / 2744 / 2610. O `mcp_server.py` da alpha.2 difere (instruções do bridge), mas a forma das respostas é a mesma.

**Correção proposta P-T50** (`patches/P-T50_mcp_compact.patch`, 122 linhas, sha256 cf83b13c9021e301d24008a5172ee9d7c90d0baf1166e968abb4112b606273f8, contra main). Cada ferramenta devolve `Annotated[CallToolResult, <tipo>]` com um único TextContent compacto e o mesmo dado em structuredContent; `list_active_tasks` vira `{"result": [...]}` no structured, como o SDK já fazia.

**Resultado com P-T50 (árvore mm50).**
- Texto: 3718 → 2608 pieces (−29,9%). `list_active_tasks`: 10 blocos → 1.
- `tools/list` idêntico byte a byte (4759 bytes): esquemas de saída e entrada não mudam.
- Tarefa inexistente continua isError com o mesmo texto.
- Testes `tests/test_pt50_mcp_compact.py`: 8/8 em mm50; em main 6 falham, 2 passam.
- Suíte completa mm50: 1223 aprovados / 8 reprovados, mesmo conjunto de falhas da main (as 8 são `git rev-parse` fora de repositório, ambientais). `data/suites/mm50_pt50.txt`.

**Análise.** A economia vale para o texto. Se o cliente também entrega structuredContent ao modelo, o ganho real depende do cliente; não medi isso com cliente real (Claude Code, opencode) e não afirmo. Muda o formato textual que clientes veem: decisão do Maxx. P-T50 não foi aplicada nem testada na alpha.2.

**Resultados negativos.** Nenhum comportamento de erro mudou; nenhuma redução em structuredContent (já era compacto).

## DUET-051 · Modularidade: revisão da própria P-E22 e ciclo real de comandos (revisão da própria autoria, Baixa)

**Contexto.** DUET-022 já propôs o `__init__` preguiçoso (P-E22) e DUET-032 já mediu o grafo. Esta missão reproduz os dois com scripts novos, ataca a P-E22 e mede o ciclo de comandos inteiro, que ainda não tinha sido medido.

**Experimentos.** `scripts/m51_import_graph.py` (grafo por AST; nível: análise estática), `scripts/m51_startup.py` (importação do CLI e `--help`, 20 processos novos, mediana; medição física local), `scripts/m51_cycle.py` (ciclo real de 7 comandos: bootstrap, resume, context, routes, plan, new, checkpoint; 8 repetições alternando árvores; medição física local), `scripts/mutate_po51.py` (mutação).

**Reprodução (main 66b1190; alpha.2 igual).**
- Confirma DUET-032: o `__init__` importa 25 submódulos e `openrouter` no topo; todo comando carrega 38 módulos do pacote, `cryptography`, `urllib.request`, `http.client` e `ssl`, sem chamada de rede. Importar o CLI: 138 ms (DUET-032 mediu 120 ms em outra carga da máquina; Python vazio: 14 ms). Sem ciclos no topo; ciclos só por importação tardia: mission↔trajectory (já visto) e openrouter.adapters↔transport (novo). `openrouter.benchmark_4c2` e `openrouter.mp_workers` não são alcançáveis pelos pontos de entrada.
- Nenhum módulo tem efeito colateral no topo (chamadas soltas, registro, `atexit`, `signal`), o que reduz o risco de qualquer `__init__` preguiçoso.

**Falhas na minha P-E22 (novas).**
- D51-1 (Baixa, regressão da própria correção): com P-E22, `import ai_coordinator; ai_coordinator.storage` dá AttributeError. Na main funciona, porque a importação ansiosa deixa os submódulos como atributos. A suíte não pega isso; código externo pegaria.
- D51-2 (Baixa): a main envolve `manifest_auth` e `openrouter` em `try/except ImportError: pass`, que esconde qualquer erro de importação nesses módulos, inclusive bug interno (~70 nomes somem sem aviso). A P-E22 manteve isso (`AttributeError(name) from None`, sem a causa).

**Correção P-O51 (substitui a P-E22).** `scripts/apply_po51.py` gera o `__init__` preguiçoso como a P-E22 e acrescenta: submódulo como atributo volta a funcionar; dependência opcional ausente continua dando AttributeError (hasattr False), agora com a causa encadeada e o motivo na mensagem; recusa gerar se um nome exportado coincidir com um submódulo. Patches: `P-O51_lazy_init_main.patch` (sha256 1539310ca8bd8f019f42594d7b53d169f16b8bb47502e1008afd3dc448b73c4b) e `P-O51_lazy_init_alpha2.patch` (sha256 49acf2b6c9ff1f6eff8ad06300531bf56dc41c5b172c28801b159b0c033a7fec). São longos porque o arquivo é gerado; revisar pelo script.

**Resultados.**
- Importar o CLI: 138 → 76 ms (−45%); módulos do pacote 38 → 19; sem cryptography nem pilha de rede. `--help`: 180 → 108 ms (−40%). alpha.2: 135 → 75 ms e 179 → 109 ms. Igual à P-E22 em desempenho.
- Ciclo real de 7 comandos (main): 1251 → 951 ms (−24%). Os comandos que abrem o banco ainda custam ~140 ms (storage, telemetry; no `context`, `ai_memory_adapter` importa `urllib.request` no topo, 17 ms). Recomendação sem patch, junto da D32-1.
- Testes `tests/test_po51_lazy_init.py`: 9/9 em main+P-O51 e alpha.2+P-O51; main e alpha.2 sem correção: 4 falham, 5 passam; main+P-E22: 2 falham (D51-1 e D51-2), 7 passam. Os 4 testes antigos da P-E22 passam na P-O51.
- Mutação: 5 de 6 mortos; o sobrevivente (M4, nome privado tenta submódulo) é equivalente.
- Suítes completas: main+P-O51 1223/8 e alpha.2+P-O51 1270/8, mesmos conjuntos de falhas das bases.

**Análise.** O ganho de partida se confirma pela segunda vez com scripts independentes, mas a primeira versão da correção quebrava um uso comum do pacote. Recomendo considerar só a P-O51, não a P-E22. Aplicar continua sendo decisão do Maxx.

## DUET-052 · Processamento distribuído: dois agentes na mesma pasta a partir de contêineres diferentes (frente E, Média)

**Hipótese H52.** O coordenador decide se um worker está vivo consultando o PID no sistema operacional local. Se dois agentes usam a mesma pasta de dados a partir de namespaces de processos diferentes (contêiner, devcontainer, WSL, outra máquina com pasta compartilhada), o PID gravado por um não significa nada para o outro. **Confirmada.**

**Experimento** (`scripts/e52_pid_namespace.py`, dados `data/d52/`). Medição física: Linux real (kernel do ambiente), `unshare --pid --fork --mount-proc` cria um namespace de PIDs novo com a mesma pasta e o mesmo SQLite. O agente 1 reserva uma execução e mantém um worker real (`sleep`) rodando; o agente 2 chama `resume` na mesma tarefa (o que todo agente faz ao retomar) e tenta reservar de novo; depois o agente 1 tenta gravar o resultado. 5 repetições por cenário, main e alpha.2.

| Cenário (5 repetições cada) | main e alpha.2 (iguais) | com P-D52 |
|---|---|---|
| E1 controle, mesmo namespace: worker vivo marcado interrompido / segunda reserva aceita / resultado perdido | 0 / 0 / 0 | 0 / 0 / 0 |
| E2 agente 2 em contêiner | 5 / 5 / 5 | 0 / 0 / 0 |
| E3 agente 1 em contêiner | 5 / 5 / 5 | 0 / 0 / 0 |
| E4 cada agente em um contêiner | 5 / 5 / 5 | 0 / 0 / 0 |

- **D52-1 Média (distribuído, continuidade):** em 15 de 15 corridas entre namespaces diferentes, o `resume` do segundo agente marcou como `interrupted` um worker que estava rodando, aceitou uma segunda reserva (dois workers na mesma tarefa, com possível gasto duplicado de chamadas) e o resultado do primeiro worker foi recusado ("Transicao de estado invalida: interrupted -> complete"). A execução não guarda em que host ou namespace o PID foi gravado. A documentação não diz se compartilhar a pasta entre contêineres é suportado; se for, a gravidade sobe para Alta.
- **D52-2 Baixa (simulação):** quando a consulta ao processo falha (`PermissionError`, forçado com mock em `scripts/e52b_identity_unknown.py`), a execução vai para `identity_unknown`, mas a reserva só olha os estados ativos e aceita um segundo worker com o primeiro ainda vivo. A ativação de trajetória já trata `identity_unknown` como bloqueio; a reserva não. Além disso, `recover` não aceitava `identity_unknown`, então não havia caminho manual para sair desse estado.

**Correção proposta P-D52** (`scripts/apply_pd52.py`; `patches/P-D52_foreign_runs_main.patch` sha256 7a88496ab0935f53880654838074037f8186d231bc334c7128b50ac8f2c2d570 e `P-D52_foreign_runs_alpha2.patch` sha256 6129e0248a47059d690ca4a75bf91dfcd50a9d1c3c544f2651aee157659a71ee, 138 linhas cada, storage.py e cli.py):
1. A reserva grava `owner_host` (boot do kernel + namespace de PIDs no Linux; nome do host fora dele). Coluna nova com migração automática.
2. `reconcile` não conclui nada sobre execução de outro host ou namespace: deixa como está.
3. A reserva também bloqueia `identity_unknown`, com mensagem própria.
4. `recover` aceita `identity_unknown` e, para execução de outro host, exige `--foreign` (CLI) ou `allow_foreign=True`, depois que a pessoa confirma que o processo acabou.

**Testes** `tests/test_pd52_foreign_runs.py` (9, inclui um teste físico com `unshare`): 9/9 em main+P-D52 e alpha.2+P-D52; sem a correção 8 falham e 1 passa (o controle no mesmo host). Mutação `scripts/mutate_pd52.py`: 7 de 7 mortos. Suítes completas: main+P-D52 1223/8 e alpha.2+P-D52 1270/8, mesmos conjuntos de falhas das bases.

**Limitações e decisões.** Execuções antigas (sem `owner_host`) continuam com o comportamento anterior. Uma execução de um host que sumiu para sempre fica bloqueando a tarefa até alguém usar `recover --foreign`; expirar automaticamente pelo último heartbeat é decisão do Maxx (mesma família de D40-2). Fora do Linux a identidade é só o nome do host. Não testei máquinas físicas separadas nem pasta em disco de rede; SQLite em disco de rede ou em pastas sincronizadas não é seguro por si só, então a recomendação é documentar que a pasta de dados deve ficar num único kernel, mesmo com a correção.

## DUET-053 · Validação integrada: as correções juntas, em main e alpha.2 (frente G e todas as dimensões)

**Pergunta.** As correções propostas desde DUET-014 foram testadas uma de cada vez. Elas entram juntas, sem conflito e sem uma quebrar a outra? Quanto o conjunto muda o custo contra o fluxo nativo de DUET-021? **Nível:** validação integrada local (árvores de pesquisa, processos reais). Não é homologação e não vale para a candidata consolidada, que não está disponível.

**Montagem** (`scripts/d53_stack.sh`, aplica em ordem com `patch --dry-run` antes de cada uma):
- **main integrada** (`/home/claude/mint`, 16 correções): P-A1+A1.1, P-C29+C29.1, P-S37, P-M37, P-M39, P-M45, P-S42 (variante main), P-A46, P-E48, P-T49, P-T50, P-U34, P-U47, P-D52, P-T19, P-O51.
- **alpha.2 integrada** (`/home/claude/a2int53`, 16 correções): as mesmas, com as variantes de alpha.2 de P-M37, P-S42, P-A46, P-E48, P-D52 e P-O51.
- **Ficaram de fora, com motivo:** P-M25, P-D17 e P-D41 foram feitas sobre a árvore do PROBATIO 002 (main + I1 + I2 + D-reconcile-v2) e não entram na main pura (o arquivo `external_reconcile.py` não existe nela); P-A18 e P-A18.1 dependem do módulo adaptativo, ausente na main; P-E22 foi substituída por P-O51.

**Conflitos encontrados.** Só um: P-T50 não entra depois de P-M37 (as duas mexem nas mesmas funções do servidor MCP; o conflito é de texto, não de lógica). Fiz o gerador `scripts/apply_pt50.py`, conferido byte a byte contra o patch original na main pura, e gerei `patches/P-T50_on_P-M37.patch` (main) e `patches/P-T50_alpha2_on_P-M37.patch` (alpha.2). Na alpha.2 a correção cobre as 8 ferramentas centrais; as 5 ferramentas da ponte experimental continuam com a saída de antes.

**Resultados.**

| Verificação | main integrada | alpha.2 integrada |
|---|---|---|
| Suíte completa | 1228 ok / 8 falhas (base 1223/8; +5 testes de P-T19) | 1275 ok / 8 falhas (base 1270/8) |
| Falhas | as mesmas 8 da base (ambiente: árvore sem git) | as mesmas 8 da base |
| Testes das correções | 16 arquivos, 144 ok, 3 pulados (funções que só existem na alpha.2) | 17 arquivos, 151 ok |
| Agentes em contêineres (DUET-052, 4 cenários × 5) | 0 de 20 com worker marcado interrompido, reserva duplicada ou resultado perdido | 0 de 20 |
| Texto MCP no ciclo de DUET-050 (pieces) | 3718 → 2707 (−27%) | 3732 → 2723 (−27%) |

Fluxo criar → checkpoint → retomar (`scripts/d21_native_bench.py`, 3 sementes × 30 fluxos, ordem embaralhada, medição física):

| Árvore | Tempo por fluxo p50 | Vezes o nativo | Memória máx. | Disco após 30 tarefas | Falhas |
|---|---|---|---|---|---|
| nativo | 83–89 ms | 1,0× | 14 MB | 2,8 KB | 0 |
| main | 532–556 ms | 6,4–6,7× | 36–39 MB | 444,6 KB | 0 |
| main + só P-O51 | 419–422 ms | 4,8–5,1× | 27 MB | 444,6 KB | 0 |
| main integrada | 422–437 ms | 5,0–5,2× | 27–28 MB | 469,2 KB | 0 |
| alpha.2 | 548–555 ms | 6,2–6,5× | 36 MB | 444,7 KB | 0 |
| alpha.2 integrada | 439–455 ms | 5,1–5,2× | 28 MB | 469,3 KB | 0 |

**Análise.**
- As 16 correções convivem: nenhuma suíte mudou de resultado e todos os testes de cada correção passam juntos. Isto é a primeira vez que P-T50 roda na alpha.2 (8/8), o que fecha essa pendência de DUET-050 para as ferramentas centrais.
- O ganho de tempo vem quase todo de P-O51 (−20% a −24%). As outras 15 correções juntas custam de 3 a 15 ms por fluxo (até 3,5%), dentro do que cada uma mostrou sozinha.
- **Custo novo visto só na integração (D53-1, Baixa, eficiência):** o banco novo nasce com 5 tabelas, 1 índice e 3 gatilhos a mais (busca por texto de P-M45 e índice de P-M39), +24,6 KB (+5,5%) de custo fixo por instalação. Não cresce com as tarefas.
- **Interação entre correções (D53-2, observação):** P-C29 faz o bootstrap mostrar as tarefas que antes ficavam escondidas, e com 10 tarefas a resposta cresce de 2094 para 2512 bytes. P-T50 compensa: mesmo assim o texto total do ciclo MCP cai 27% (seria cerca de 30% sem P-C29). Medido em `data/d53/mcp_a2_plus_c29_only.json`.
- O teste de P-U34 só passa com `PYTHONPATH` absoluto, porque o próprio teste roda o CLI a partir de `/tmp`. É detalhe do teste, não do coordenador; em main sem a correção, 5 dos 6 falham do mesmo jeito.
- Mesmo com tudo junto, o coordenador continua cerca de 5× mais lento que o script nativo por fluxo de CLI. O resto do custo está em abrir o banco (31+ tabelas), telemetria e adaptador de memória (DUET-051). Dentro de um processo só (MCP) o fluxo já era ~11,5 ms (DUET-021).

**Hipóteses.** H53a (as correções entram juntas sem quebrar nada): confirmada, com um conflito de texto resolvido. H53b (o ganho de cada correção soma): descartada para tempo (o ganho é de P-O51; as outras são neutras ou custam pouco), confirmada para tokens no MCP.

**Evidências.** `data/d53/` (nativo por semente, contêineres, MCP, listas de testes), `data/suites/mint_integrated.txt`, `data/suites/a2int53_integrated.txt`, `scripts/d53_stack.sh`, `scripts/apply_pt50.py`, os dois patches novos de P-T50.

**Limitações.** Árvores de pesquisa, não a candidata consolidada. Sem o conjunto do PROBATIO 002 (P-M25, P-D17, P-D41 ficam para uma integração sobre aquela árvore). Ordem de aplicação única; não testei todas as ordens. Máquina de nuvem com 4 CPUs compartilhadas.

## DUET-054 · Integração sobre a árvore do PROBATIO 002 e a janela de 100 da busca verificada (frente B, Média)

**Pergunta.** As correções de DUET-053 também entram na árvore do PROBATIO 002 (main + I1-verified + I2-migration + D-reconcile-v2, `/home/claude/mi`), junto com as três que só existem lá (P-M25, P-D17, P-D41)? **Nível:** validação integrada local; os testes de conhecimento são execução real do núcleo em SQLite em memória. As quatro decisões do PROBATIO 002 continuam sendo do Maxx; aqui a árvore é só base de teste.

**Montagem** (`/home/claude/miint`, 19 correções): P-M25, P-D17, P-D41 e as 16 de DUET-053. Duas não entraram limpas:
- P-T50: mesmo conflito de texto com P-M37; usei o gerador de DUET-053 (resultado idêntico ao da main integrada).
- P-M39 e P-M45: a camada I1 reescreveu o começo de `find()` e acrescentou tabelas ao esquema. Rebaseei à mão as duas (`patches/P-M39_P-M45_on_PROBATIO002.patch`, sha256 f2b65a23929ec6b32e2ca2f2f4b64401acc4f2548f15ee94a826bd4c7cf21dbc). O corte final do resultado e a marcação de confiança da I1 ficaram como estavam.

**Integração.** Suíte completa: 1259 ok / 2 falhas, as mesmas 2 de ambiente da base `mi` (esta árvore tem git, por isso não aparecem as 6 de `git rev-parse`). Agentes em contêineres (DUET-052): 0 de 20. Os testes de P-M39 e P-M45 falham na árvore integrada (8 de 9 e 11 de 13) porque a I1 muda o padrão de `find()` para "só verificado"; com o núcleo criado em modo LEGACY, que é o caminho que as duas correções mudam, passam 9/9 e 13/13 (variantes `tests/test_pm39_find_window_legacy_trust.py` e `tests/test_pm45_fts_find_legacy_trust.py`; na `mi` sem as correções, 7 e 1 falham). Os 4 testes que "falham" em P-M25 e P-D17 são os controles que exigem o comportamento antigo, como esperado.

**Descoberta D54-1 (Média, memória coletiva, execução real).** Na busca verificada por texto (sem chave de fato), `find_trusted` pede 100 candidatos a `find()` e só depois julga confiança. Qualquer agente que grave 100 notas com as mesmas palavras faz um fato verificado virar "desconhecido" (`scripts/e54_trusted_text_window.py`, `data/d54/`):

| Fato verificado encontrado? | 1 | 50 | 99 | 100 | 101 | 300 notas | 1.000 e 10.000 notas (`e54_cost.py`) |
|---|---|---|---|---|---|---|---|
| T1 fato antigo, notas novas · `mi` | sim | sim | sim | sim | sim | sim | **não** |
| T1 · `mi` integrada (com P-M39) | sim | sim | sim | **não** | **não** | **não** | **não** |
| T2 fato novo, notas antigas · `mi` | sim | sim | sim | **não** | **não** | **não** | — |
| T2 · `mi` integrada | sim | sim | sim | sim | sim | sim | — |
| T1 e T2 · com P-F54 (as duas árvores) | sim | sim | sim | sim | sim | sim | sim |

A integração não cria a falha, mas muda qual versão some: na `mi` some o fato novo (desempate pela mais antiga), com P-M39 some o antigo (desempate pela mais nova). DUET-025 já tinha deixado registrado que a busca só por texto continuava com janela; aqui ela foi medida e corrigida.

**Correção P-F54** (`scripts/apply_pf54.py`; `patches/P-F54_trusted_text_window_probatio002.patch` sha256 90523458a6a742bf089fc20dc203b4a96bd18da13022c2d7a151c03bff7ed8e7 e `..._probatio002_integrated.patch` sha256 d7743476e283acb8f56fb4012e0ebb96607a730f8cc974f5f0fdb09f21042593, 50 linhas cada): a janela de 100 continua igual e continua sendo a única fonte do diagnóstico `withheld`; a correção acrescenta as entradas que podem ser confiáveis e ficaram fora dela (estado ativo, evidência confiável e vínculo de fonte não invalidado, que só o supervisor cria). `_trust_verdict` continua sendo o juiz final.
- **Primeira versão recusada pela própria suíte:** a v1 trocava a janela pela lista pré-filtrada e apagava os motivos `invalidated` e `unverified` do diagnóstico; `test_knowledge_migration::test_11` falhou. A v2 acima corrige isso.
- **Testes** `tests/test_pf54_trusted_text_window.py` (10): 10/10 em `mi`+P-F54 e na integrada+P-F54; sem a correção, 2 falham na `mi` e 6 na integrada. Mutação (`scripts/mutate_pf54.py`): 8 de 8 mortos.
- **Suítes:** `mi`+P-F54 1254 ok / 2, integrada+P-F54 1259 ok / 2, mesmas falhas da base. Na árvore final (20 correções) os 20 arquivos de teste das correções passam (166 ok, 3 pulados) e o cenário de contêineres fica em 0 de 20.
- **Custo** (`data/d54/cost_*.json`, p50 de 30 buscas): com 10.000 notas, `mi` 21,4 → 29,1 ms; integrada 3,0 → 4,9 ms. Com 1.000 notas, +0,5 ms nas duas.

**Hipóteses.** H54a (as correções entram na árvore do PROBATIO 002): confirmada, com P-M39 e P-M45 rebaseadas. H54b (P-M39 resolve sozinha a janela da busca verificada): descartada; ela só muda qual lado perde.

**Limitações.** Um supervisor que vincule mais de 100 entradas com as mesmas palavras ainda enche a janela acrescentada; o corte final continua em `limit`. Sem a candidata consolidada, não sei se esse código sobreviveu. P-F54 é de minha autoria, então os testes dela são revisão própria, não auditoria independente.

## DUET-055 · Reprodução com sementes novas, agora nas árvores integradas (todas as frentes)
**Objetivo:** repetir, com sementes que nunca usei, os experimentos que sustentam descobertas Médias, nas bases (main 66b1190, alpha.2 89f3b4f, `mi`) e nas árvores integradas de DUET-053/054 (`mint`, `a2int53`, `miintf54`). **Nível:** execução real; reprodução pela mesma auditoria (não é reprodução independente). Mesmos scripts; a única mudança foi permitir escolher as sementes em `t29` e `t33` pela variável `SEEDS` (padrão igual ao anterior). Lotes: `scripts/d55_batch.sh`, `d55_d38.sh`, `d55_d45.sh`; resumo `scripts/d55_summarize.py`; dados `data/d55/`.

| Descoberta | Experimento e sementes novas | Base | Árvore integrada | Antes |
|---|---|---|---|---|
| D14 cancelamento sobrescrito (P-A1/A1.1) | b1, 3 × 100 corridas, sementes 7/8/9 | main 185 (66/63/56), resultado após cancelar 125; alpha.2 37 (8/16/13), 29 | mint 0 / 0; a2int53 0 / 0 | main 165–188, alpha.2 33–38 por 300 |
| D29 tarefas escondidas no bootstrap (P-C29) | t29, K de 4 a 40, sementes 4/5/6 | main, alpha.2 e mi: 0 até K=8, depois 17/65/113/141 duplicatas | mint, a2int53, miintf54: 0 em todos os K | mesmo padrão |
| D33-1 corte ambíguo e teto de 50 (P-C29.1) | t33, 3 cenários × 2 políticas, sementes 4/5/6 | 109 duplicatas nos cenários de 20; 168 com 70 tarefas | 0 nos cenários de 20, 0 gravações na tarefa errada; **33 com 70 tarefas** | 31 com 70 tarefas |
| D38-1 reserva presa por leve (P-A18.1) | d38 fis, 20 s, sementes 4/5/6 | ma age500: espera máxima da pesada 554 / **1479** / 609 ms; reservas por leve 5 / 206 / 136 | ma181: 560 / 562 / 559 ms; 0 reservas por leve | ma 841–1261, ma181 553–561 |
| D40-1 segundo caminho de compensação (P-D17 + P-D41) | d40, 120 recursos, sementes 4/5/6 | mi: S2 120 duplicadas por semente; S3b 8/4/7; S3c 10/13/15; S4 30; S6x 120 regressões | miintf54, chamadores sem mudança: 0 duplicadas em S2, S3, S3b, S3c, S4 (S4 fica 30 pendentes, D40-2); com dono explícito: 0 e 30 compensados | S3b/S3c continuavam duplicando só com P-D17 |
| D35 processos mortos no meio da gravação | s35b, 16 processos, 8 mortos, sementes 6/7/8 | main: integridade ok, nova gravação ok | mint: igual | igual |
| D45 índice de texto não muda resultados (P-M45) | d45, 4 corpora × 300 consultas, sementes 21–24 (um com 97% português comum, um com teto 50) | main + P-M39 (`mki`) | mint: **0 consultas diferentes** em 1.200, cerca de 38 mil resultados | 0 em 3.600 |

- **Reproduzido:** todas as falhas voltam nas bases com sementes novas, nas mesmas ordens de grandeza; nas árvores integradas, as correções seguem zerando os mesmos cenários. Isso vale para as correções juntas, não só uma por vez.
- **D38-1 depende da carga:** a semente 4 sorteou menos tarefas leves (495 contra 527–553) e a fila não acumulou; o defeito só aparece com acúmulo (sementes 5 e 6). Na semente 5 a pesada esperou 1.479 ms, acima do pior caso anterior (1.261 ms). P-A18.1 ficou entre 559 e 562 ms nas três.
- **Hipótese descartada (H55):** "a busca integrada muda resultados em relação à main". A primeira comparação, contra a main pura, deu 293 a 298 consultas diferentes em 300. Investiguei: a main pura só olha as 1.000 entradas mais novas (D39-1), então devolve resultados piores; a integrada devolve as entradas mais antigas com nota maior (em 17 consultas, a resposta da integrada é um superconjunto). Comparando com a main + P-M39, que é a referência certa para o índice, a diferença é 0. O efeito é da correção da janela, não do índice.
- **Limites que continuam:** S1b (destino mente em 10%: 7/4/10 aplicações erradas, iguais com e sem correção) e S5 (efeito tardio, 54 órfãos com chamadores sem mudança) exigem algo no destino; teto de 50 do bootstrap (33 duplicatas com 70 tarefas) depende da decisão do Maxx; D40-2 (30 pendentes até o arrendamento vencer).
- **Limitações:** mesmo host com 4 CPUs compartilhadas; agentes simulados em t29/t33; destino externo simulado em d40; o despachante adaptativo continua fora do runtime da main; nada disso valida alpha.3 ou a candidata consolidada.

## DUET-056 · Estabilidade sob carga mista longa: as árvores perdem ritmo com o tempo? (dimensões estabilidade e eficiência)
**Hipótese H56:** com tarefas, checkpoints, bootstrap e memória sendo usados juntos por alguns minutos, as bases perdem ritmo por causa da busca por texto (D39-2), e as árvores integradas não; nenhuma das seis tem erro, vazamento de memória ou crescimento anormal do banco.

**Experimento** (`scripts/s56_soak.py`, `scripts/d56_batch.sh`, resumo `scripts/d56_summarize.py`, dados `data/d56/`): um processo, banco em disco, 240 s por árvore, janelas de 30 s, semente 56, uma árvore por vez. Mistura sorteada: bootstrap 20%, retomar + checkpoint 35%, nova tarefa 5% (até 60 ativas), captura de conhecimento 25%, busca por texto 15%. Nas árvores do PROBATIO 002 a busca usa confiança LEGACY, para comparar o mesmo caminho; a busca verificada não entra aqui. **Nível:** execução real com carga sintética, medição física no mesmo host (4 CPUs compartilhadas).

| árvore | operações por janela, 1ª → última | busca p50, 1ª → última (ms) | busca p95 final | checkpoint p50 | bootstrap p50 | entradas no fim | memória máx. | erros |
|---|---|---|---|---|---|---|---|---|
| main | 10.978 → 3.784 (−66%) | 14,9 → 41,8 | 61,7 | 0,79 → 1,01 | 0,15 → 0,19 | 12.901 | 43 MB | 0 |
| main integrada (`mint`) | 17.456 → 18.346 (+5%) | 3,5 → 2,7 | 12,7 | 0,91 → 0,79 | 0,33 → 0,31 | 34.755 | 36 MB | 0 |
| alpha.2 | 10.741 → 4.277 (−60%) | 15,3 → 38,8 | 47,7 | 0,82 → 0,92 | 0,16 → 0,18 | 12.459 | 43 MB | 0 |
| alpha.2 integrada (`a2int53`) | 16.805 → 16.117 (−4%) | 3,5 → 3,2 | 16,4 | 0,92 → 0,91 | 0,34 → 0,35 | 34.471 | 36 MB | 0 |
| `mi` (PROBATIO 002) | 10.799 → 4.519 (−58%) | 15,2 → 38,0 | 43,0 | 0,83 → 0,83 | 0,16 → 0,16 | 12.789 | 43 MB | 0 |
| `miintf54` | 18.743 → 19.708 (+5%) | 3,6 → 2,6 | 11,5 | 0,81 → 0,72 | 0,31 → 0,30 | 37.512 | 36 MB | 0 |

- **H56 confirmada.** Nas três bases o ritmo cai 58–66% em 4 minutos, e a causa é a busca: o p50 sobe de 15 para 38–42 ms enquanto checkpoint, captura e bootstrap quase não mudam. Nas integradas o ritmo fica estável (−4% a +5%) e a busca fica entre 2,6 e 3,6 ms, mesmo com quase 3 vezes mais entradas. No total dos 4 minutos, as integradas fizeram 2,7 a 3,0 vezes mais operações (137.903 a 150.110 contra 49.179 a 50.880).
- **Sem sinal de vazamento:** a memória máxima para de crescer depois de 1 a 2 minutos em todas (43 MB nas bases, 36 MB nas integradas). Nenhum erro em cerca de 578 mil operações.
- **Banco:** cresce cerca de 1,0 a 1,1 KB por entrada capturada nas seis árvores (o número inclui o histórico de checkpoints); as integradas não gastam mais disco por entrada, só gravam mais porque fazem mais.
- **Custo observado:** com 60 tarefas ativas, o bootstrap das integradas leva o dobro (0,15 → 0,31–0,35 ms), porque passa a listar as tarefas que antes ficavam escondidas (P-C29, já registrado em D53-2). Em termos absolutos é 0,2 ms por chamada.
- **Nenhuma descoberta nova.** O experimento reproduz D39-2 sob carga mista e mostra que P-M39 + P-M45 resolvem também nesse cenário.
- **Limitações:** um processo só (concorrência foi medida em DUET-035 e DUET-052); 4 minutos não mostram o comportamento de dias; carga sintética; a busca verificada do PROBATIO 002 não foi exercitada; mesmo host para todas as árvores, em sequência.

## DUET-057 · Os ataques das missões de segurança, repetidos nas árvores integradas (frentes A e F, segurança e estabilidade)
> **Material privado, não publicar.** Repete os ataques de DUET-042, DUET-046 e D48-3, que seguem sem correção em main e alpha.2.

**Hipótese H57:** com as 16 a 20 correções aplicadas juntas, os ataques de DUET-037, 042, 043, 046 e 048 continuam bloqueados, como estavam com cada patch isolado; nenhuma correção desfaz outra.

**Experimento** (`scripts/d57_batch.sh`, resumo `scripts/d57_summarize.py`, dados `data/d57/`, tabela `data/d57/summary_security.txt`): os mesmos scripts das missões originais, sem mudança, em main, alpha.2 e nas três árvores integradas. **Nível:** execução real dos ataques no mesmo host (Linux, root), validação integrada. Não é homologação.

| árvore | s42 corrida: escritas fora / leituras privadas | s42c chave lida pelo worker confinado | s42b ponta a ponta | s42d memória extra (MB) | s43/s43b gravados fora | s46 mesma chamada depois da aprovação / MiB retidos / pico | s48 segredo vazio com chave válida | d37b credenciais em texto puro |
|---|---|---|---|---|---|---|---|---|
| main | 311 / 347 | 6 | – | 256 | 0 / 0 | pede aprovação de novo / 400,1 / 511,7 | aceito | 7 de 8 |
| main integrada | 0 / 0 | 0 | – | 0 | 0 / 0 | executa / 0,1 / 1,0 | recusado | 0 de 8 |
| alpha.2 | 431 / 440 | 8 | 120 | 0 | 0 / 0 | pede aprovação de novo / 400,1 / 511,9 | aceito | 7 de 8 |
| alpha.2 integrada | 0 / 0 | 0 | 0 | 0 | 0 / 0 | executa / 0,1 / 1,0 | recusado | 0 de 8 |
| `miintf54` | 0 / 0 | 0 | – | 0 | 0 / 0 | executa / 0,1 / 0,9 | recusado | 0 de 8 |

- **H57 confirmada.** Todos os ataques que passavam nas bases ficam bloqueados nas três integradas, com os mesmos números que cada patch tinha sozinho. Nas integradas, uma rajada de 60 chamadas dá 17 pedidos de aprovação e 43 recusas por limite de taxa (P-A46). Os estados quebrados de credencial (D48-1 e D48-3) são todos recusados com um erro só, `CredentialStateError`; nas bases eles aparecem como `FileExistsError` ou `ValueError`.
- **Disco cheio (s48_diskfull):** igual em main e na integrada: o checkpoint falha enquanto o disco está cheio, volta a funcionar quando sobra espaço, e o banco passa na verificação.

### Parte B: banco danificado, com mais sementes
Em DUET-048 eu escrevi que "um banco corrompido falha fechado (bom)" (D48-4). Isso se apoiava em poucos casos. Aqui repeti com 15 sementes e dois tipos de dano por árvore (`scripts/s57_corrupt_many.py`, que reaproveita o banco e o uso de `s48_corrupt.py`):
- **páginas:** 8 páginas do arquivo trocadas por bytes aleatórios;
- **bit:** 1 byte invertido em 20 páginas.

| árvore | páginas: abre / recusa | bit: abre com tarefas ilegíveis / recusa (tipo do erro) |
|---|---|---|
| main | 6 / 9 | 2 / 13 (UnicodeDecodeError 8, DatabaseError 5) |
| alpha.2 | 6 / 9 | igual a main |
| main integrada | 9 / 6 | 5 / 10 (DatabaseError 5, UnicodeDecodeError 4, OperationalError 1) |
| alpha.2 integrada | 9 / 6 | igual à main integrada |
| `mi` | 7 / 8 | 5 / 10 (DatabaseError 5, UnicodeDecodeError 3, OperationalError 2) |
| `miintf54` | 7 / 8 | 6 / 9 (DatabaseError 4, UnicodeDecodeError 3, OperationalError 2); 1 dos 6 sem efeito nenhum |

Depois de abrir, usei a API como um usuário usaria (`resume` nas 40 tarefas, `new_task`, `bootstrap`; dados em `data/d57/corrupt_api_{m,mint,miintf54}.json`):
- main: abriu 8 de 30; `new_task` funcionou em 5, `bootstrap` em 3; das 320 retomadas, 184 funcionaram e 136 falharam (`DatabaseError` ou `OperationalError`).
- main integrada: abriu 14; `new_task` em 9, `bootstrap` em 9; 345 retomadas ok, 215 falharam.
- `miintf54`: abriu 13; `new_task` em 11, `bootstrap` em 9; 448 ok, 72 falharam.
- Nos casos de bit invertido, a verificação rápida do SQLite (`PRAGMA quick_check`) passa, `bootstrap` funciona e só 1 a 5 das 40 tarefas falham ao retomar. O SQLite não tem soma de verificação por página, então o dano no conteúdo de um snapshot só aparece quando aquela tarefa é lida.

- **D57-1 Média (estabilidade):** o coordenador abre e usa um banco danificado sem verificar. Em cerca de metade dos danos de página ele abre, aceita tarefas novas e falha só em parte das leituras; com um byte trocado, nada avisa até a tarefa afetada ser retomada. O erro também não é um só: `DatabaseError`, `OperationalError` e `UnicodeDecodeError`, este último já na abertura. **Isso corrige D48-4:** o banco danificado não falha fechado de forma confiável. O comportamento é o mesmo nas bases, então não vem dos patches; a diferença entre árvores vem do número de páginas do arquivo (113 a 131), que muda onde o dano cai.
- **Proposta (ainda sem patch):** rodar a verificação na abertura, ou depois de um desligamento sem fechamento limpo; transformar os três tipos de erro em um só, com mensagem que diga como recuperar; validar o snapshot de cada tarefa ao ler e marcar a tarefa como danificada em vez de quebrar; e somar a isso a cópia de segurança ou exportação que D48-4 já pedia.
- **Limitações:** um host, Linux, root; dano aleatório sintético, não falha real de disco; 15 sementes por tipo; o modo WAL e o desligamento no meio de uma escrita foram vistos em DUET-048, não aqui.

## DUET-058 · Correção para D57-1: verificar o banco ao abrir e usar um erro só (frente G, estabilidade e facilidade de uso)
> **Material privado até decisão do Maxx.** Não é falha de segurança, mas faz parte do mesmo conjunto de DUET-057.

**Hipótese H58:** verificar o banco na abertura (`PRAGMA quick_check(1)`) e converter todo dano detectado num erro só recusa os danos de página que hoje abrem, nomeia a tarefa quando o dano está dentro de um snapshot, não quebra nada nas suítes e custa pouco na abertura.

**Protótipo P-D57** (`patches/P-D57_main.patch`, sha256 `5d429eb6…`; testes `patches/P-D57_tests.patch`, sha256 `ab6e1af8…`, arquivo `tests/test_d57_store_integrity.py`). Só `storage.py` muda:
- novo erro `StoreIntegrityError`, que herda de `sqlite3.DatabaseError`, para quem já trata `DatabaseError` continuar funcionando. A mensagem diz qual banco (e qual tarefa, quando é o caso), pede para parar e guardar uma cópia, e diz como recuperar (cópia de segurança ou `sqlite3 … .recover` numa cópia);
- na abertura, `quick_check(1)` antes de criar o esquema; `AI_COORDINATOR_DB_CHECK=full` usa `integrity_check`, `off` desliga. A mensagem não menciona o `off`, para não convidar a seguir usando um banco danificado;
- `DatabaseError`, `UnicodeDecodeError` e as `OperationalError` que o SQLite descreve como dano viram `StoreIntegrityError`. Banco travado, disco cheio e erro de E/S continuam com o erro original;
- `Store.task()` converte leitura ilegível ou JSON inválido do snapshot em `StoreIntegrityError` com o id da tarefa. Tarefa inexistente continua `ValueError`.
- Aplica sem conflito em main, alpha.2 e nas três árvores integradas. Reverter: `patch -R -p1 < P-D57_main.patch`.

**Resultados** (`data/d58/`; nível: validação integrada no mesmo host, dano sintético):

| árvore | danos de página: abre → com P-D57 | byte invertido: abre → com P-D57 | erros ao usar o que abriu, com P-D57 |
|---|---|---|---|
| main | 6 de 15 → 0 | 2 → 2 | 4 retomadas de 80, todas `StoreIntegrityError` com a tarefa |
| alpha.2 | 6 → 0 | 2 → 2 | 4 de 80, mesmo erro |
| main integrada | 9 → 0 | 5 → 5 | 11 de 200, mesmo erro |
| alpha.2 integrada | 9 → 0 | 5 → 5 | 11 de 200, mesmo erro |
| `miintf54` | 7 → 0 | 6 → 6 (1 sem efeito em nada) | 12 de 240, mesmo erro |

- **Linha de comando** (`scripts/s58_cli.py`, dano de página semente 3): em main, `context` e `resume` saem com "database disk image is malformed", mas **`new` grava uma tarefa nova no banco danificado e sai com sucesso**. Com P-D57, os três comandos recusam com a mesma mensagem de recuperação.
- **Suítes completas com P-D57:** main 1.238 aprovados (1.223 + 15 novos), alpha.2 1.285 (1.270 + 15), main integrada 1.243, alpha.2 integrada 1.290, `miintf54` 1.274 (1.259 + 15). As falhas são só as ambientais já conhecidas (8 nas quatro primeiras, 2 em `miintf54`), com a mesma lista. Depois disso mudei só o texto da mensagem e reexecutei os 15 testes novos nas cinco árvores (todos passam).
- **Mutações:** 5 de 5 detectadas (sem verificação na abertura: 5 testes falham; JSON ruim como `ValueError`: 1; leitura sem conversão: 1; classificador sem "could not decode": 2; erro que não herda de `DatabaseError`: 2).
- **Custo** (`scripts/s58_check_cost.py`, cache quente, mediana de 3): abrir o `Store` leva cerca de 2 ms sem verificação; com `quick_check`, 2,4 ms com 1 MB, 7,2 ms com 10 MB, 58 ms com 100 MB e 172 ms com 300 MB; com `integrity_check`, 85 ms e 250 ms nos dois maiores. Cresce perto de 0,6 ms por MB. Como cada comando da linha de comando abre o banco, um banco de 100 MB (cerca de 100 mil capturas, pela medida de DUET-056) soma 58 ms a cada comando. Com cache frio deve ser mais; não consegui medir aqui.
- **H58 confirmada em parte.** Os danos de página passam a ser 100% recusados, com um erro só e mensagem que orienta, sem regressão. Mas o byte invertido dentro de um texto continua passando na verificação: o protótipo só garante que, ao ler aquela tarefa, o erro aponta a tarefa certa, e as outras seguem legíveis. Um byte trocado que continue sendo texto válido muda o conteúdo sem nenhum aviso; isso só uma soma de verificação por snapshot resolveria (mudança de esquema, não feita).
- **Decisões que ficam com o Maxx:** verificar sempre ao abrir, ou só depois de um desligamento sem fechamento limpo (arquivo `-wal` presente), para não pagar 58 ms por comando em bancos grandes; incluir ou não a soma de verificação por snapshot; tratar `StoreIntegrityError` na linha de comando para mostrar só a mensagem, sem o rastreamento do Python (hoje aparece o rastreamento inteiro); juntar com a cópia de segurança pedida em D48-4.
- **Limitações:** um host Linux, root; dano sintético; custo medido com cache quente; só `Store.task()` foi protegido na leitura (outros pontos que leem JSON do banco seguem com o erro original); autoria minha, sem revisão independente.
- **Adendo (04:10Z):** o rastreamento do Python na linha de comando só aparece em main+P-D57 sozinha. Na árvore com as 16 correções mais P-D57 (`mint57`), P-U34 já trata `sqlite3.Error`, então `context`, `resume` e `new` saem com código 2 e 389 caracteres de JSON limpo, sem rastreamento (`data/d59/cli_mint57.json`, dano de página semente 3). A decisão sobre a CLI só vale para quem adotar P-D57 sem P-U34. A proteção das outras leituras ficou para DUET-061.

## DUET-059 · Autoridade humana verificável como correção opcional no Core (frente A/F) · **MATERIAL PRIVADO**

**Origem:** D16 (Alta; Crítica com shell): um worker na mesma conta do SO assumia autoridade humana em 8 de 9 tentativas em main. Decisão do Maxx (22:08Z): identidade humana verificável, worker não assume autoridade humana, autorização continua em modo ausente.

**Hipótese H59:** um modo estrito opcional, ligado só quando há uma chave pública Ed25519 do humano registrada, fecha os caminhos que usam as interfaces do produto (A1, A1b, A3, A5, A6) sem mudar o comportamento padrão. O que depende de isolamento do SO (ler arquivos da mesma conta, trocar a chave registrada) continua aberto na mesma conta e fecha com contas separadas.

**Correção P-H59 (aplicada sobre main+16 e sobre main):**
- Novo módulo `human_authority.py`: chave pública em `auth/human_ed25519.pub` e/ou `AI_COORDINATOR_HUMAN_PUBKEY` (se as duas existirem e diferirem, recusa); concessão `{body, sig}` com dono, operações (`human_workspace`, `dag_approve`, `memory_human`), projetos, início, fim (no máximo 31 dias) e identificador; revogações assinadas em `auth/human_revocations.jsonl` (linhas sem assinatura válida são ignoradas; leitura em cache por tamanho, mtime e inode).
- `resolve_cli_principal`: no modo estrito, conta do SO, chave do supervisor ou token de sessão não bastam; exige concessão para o dono e o projeto. A concessão comprova o dono, então permite agir por outro dono só com concessão dele.
- `resolve_trajectory_proposal("approved")`: recusa worker com `AI_COORDINATOR_ROLE=worker` em qualquer modo; no modo estrito exige `dag_approve` para o projeto da tarefa e registra o id da concessão no evento.
- Experiências e insights com papel humano, autor humano ou visibilidade `private_human`: exigem `memory_human` no modo estrito.
- `AI_COORDINATOR_HUMAN_GRANT` entra na lista de variáveis que nunca chegam ao worker; CLI ganha `--human-grant`.
- Ferramenta do lado humano: `scripts/h59_grant_tool.py` (keygen, issue, revoke), testada de ponta a ponta com a CLI.

**Ataques (medição física: processos reais na mesma máquina, sem agentes de IA; `scripts/e59_strict_attacks.py`, `data/d59/attacks_*`):**

| Árvore e modo | Aceitos | Quais |
|---|---|---|
| main (DUET-016) | 8 de 9 | todos menos C1 |
| main+16, sem chave | 8 de 9 | idem; o worker ativou o passo injetado (plano revisão 2) |
| main+16+P-H59, sem chave | 6 de 9 | A5 e A5b passam a ser recusados pela guarda de worker |
| main+16+P-H59, com chave, mesma conta | 5 de 13 | A2 ler chave do supervisor, A4 emitir token de capacidade com ela, A7 usar a concessão do coordenador lida do disco dentro do escopo dela, A9a trocar a chave pública, A9b aprovar com concessão autoassinada depois da troca |
| main+16+P-H59, com chave, contas separadas | 0 de 13 | — |

- A8 (concessão roubada usada fora do escopo, aprovar trajetória) foi recusado: a concessão só cobria `human_workspace`.
- Detecção da troca de chave: um coordenador iniciado com `AI_COORDINATOR_HUMAN_PUBKEY` fixada recusa a autoridade humana depois que o worker troca o arquivo. Isso detecta, não impede: a aprovação forjada de A9b já tinha sido gravada.

**Correções na própria correção durante o ciclo:**
- D59-1 (Média, da minha versão): a primeira versão exigia concessão para todos os projetos quando a CLI não informava o projeto; uma concessão limitada a um projeto nunca funcionava no `focus`. Correção: `resolve_cli_principal(project=...)`, a CLI passa `--project`. Teste novo.
- D59-2 (Baixa, da minha versão): com 1000 revogações, cada verificação custava 118 ms (todas as assinaturas reconferidas). Com cache: 0,22 ms. Teste de cache e mutação nova.

**Custo (CPU local, mediana de 300):** resolver o principal sem chave 0,023 ms; `verify_grant` 0,18 ms; resolver com chave e concessão 0,26 ms.

**Testes:** 21 novos em `tests/test_h59_human_authority.py`. Mutações: 11 de 11 pegas (sem assinatura, sem prazo, sem revogação, portão desligado, sem dono, concessão vazando para o worker, worker aprovando, sem projeto, sem conferência do pin, sem limite de 31 dias, cache sem validação). Suíte completa de main+16+P-H59: 8 falhas / 1249 aprovados (1228 + 21), lista de falhas idêntica à de main+16. Em main+P-H59 (o mesmo patch aplicado com deslocamento de linhas): 8 falhas / 1244 aprovados (1223 + 21), lista idêntica à de main. Na candidata integrada de PROBATIO 002 com P-F54 + P-H59: 2 falhas / 1280 aprovados (1259 + 21), lista idêntica; ataques com chave na mesma conta: os mesmos 5 de 13 aceitos.

**Conclusão:** H59 confirmada em parte. Nível: medição física com processos reais e validação integrada em duas árvores; não é homologação nem teste com agentes reais.
- Fecha pelas interfaces do produto: A1, A1b, A3, A5, A5b, A6.
- Não fecha na mesma conta: A2, A4, A7, A9. Esses exigem contas separadas (a recomendação de DUET-016 continua necessária). Com contas separadas, o modo estrito acrescenta o que o isolamento sozinho não dá: autoridade humana com escopo, prazo e revogação para o modo ausente, e a chave do supervisor deixa de valer como autoridade humana se vazar (como em D42-1 pelo broker).

**Limitações e pendências de DUET-059:**
- A concessão é credencial ao portador: na mesma conta, o worker pode lê-la (A7). Vincular a concessão a uma chave efêmera do processo coordenador fica como próximo passo.
- Tokens de capacidade (A4) e tokens de sessão continuam derivados da chave do supervisor; o modo estrito não cobre a autoridade de ferramenta do broker.
- A ativação de proposta aprovada não exige concessão própria; a aprovação exige. Um worker que escreva direto no banco (mesma conta) ainda pode marcar uma proposta como aprovada.
- Leituras de insights e experiências com papel humano sem projeto exigem concessão com `*`.
- O fluxo de assinatura no dispositivo do humano foi simulado por script; não há integração com o app do Duet.
- Testado só em Linux, Python 3.13. Windows e macOS não testados.
- Correção minha; precisa de revisão independente antes de qualquer integração. Não integrada ao Core local.

## DUET-060 · MCP só com concessão humana no modo estrito (D20-1) (frente F) · **MATERIAL PRIVADO**

**Origem:** D20-1 (Alta): o MCP não identifica quem chama; qualquer processo da mesma conta cria tarefas, grava checkpoints em qualquer projeto e chama `delegate_to_worker`, que pode consumir cota.

**Hipótese H60:** com a chave humana de P-H59 registrada, exigir em cada ferramenta MCP uma concessão que cubra a operação (`mcp_read`, `mcp_write`, `mcp_delegate`) e o projeto (o da tarefa, quando a chamada traz `task_id`) impede escrita e delegação fora do escopo e limita quantas delegações um agente faz, sem mudar nada quando não há chave.

**Correção P-H60 (sobre P-H59):**
- `mcp_server._guard`: no modo estrito, `bootstrap_project`, `list_active_tasks` e `resume_task` exigem `mcp_read`; `create_task` e `save_checkpoint` exigem `mcp_write`; `delegate_to_worker` exige `mcp_delegate`. O projeto vem do argumento ou da tarefa; tarefa desconhecida exige concessão com `*`.
- `human_authority.consume`: `max_uses` por operação na concessão, contado numa tabela do banco com `UPDATE ... WHERE n < limite` dentro de `BEGIN IMMEDIATE`.
- `list_routes` e `plan_worker` continuam sem portão (não tocam projeto).

**Medição física por stdio real (`scripts/e60_mcp_foreign_client.py`, `data/d59/e60_*`):** um processo qualquer da mesma conta abre o servidor MCP e tenta quatro ações sobre o projeto B (criar tarefa, sobrescrever checkpoint de outra tarefa, delegar em tarefa alheia, ler o contexto). Delegar usa categoria inexistente, que falha antes de qualquer chamada externa.

| Árvore | Cliente estranho sem concessão | Agente com concessão para o projeto A, 3 delegações |
|---|---|---|
| main+16 | 4 de 4 aceitos | não se aplica |
| main+16+P-H59+P-H60, sem chave | 4 de 4 aceitos (compatível) | não se aplica |
| main+16+P-H59+P-H60, com chave | 0 de 4 | cria em A; recusado em B (criar e checkpoint); 3 delegações passam pelo portão, a 4ª é recusada |

**Testes:** 5 novos em `tests/test_h60_mcp_grant.py` (in-process pelo `call_tool` do SDK). Mutações: 6 de 6 pegas (sem portão em criar, tarefa sem projeto, sem consumo, delegar tratado como escrita, limite com um a mais, sem portão na leitura). Suítes completas: main+16+P-H59+P-H60 8 falhas / 1254 (1228 + 26), lista idêntica à de main+16; candidata PROBATIO+P-F54+P-H59+P-H60: 2 falhas / 1285 (1259 + 26), lista idêntica.

**Descoberta na minha correção, D60-1 (Baixa):** o uso é contado antes da validação de `delegate`; no teste, 3 chamadas com categoria inexistente gastaram as 3 delegações sem chamar nenhum modelo. **Corrigida em P-H60.1:** o portão confere a tarefa e a categoria antes de contar; categoria inexistente e tarefa desconhecida não gastam uso. O teste agora gasta os usos e confirma que uma categoria real é recusada com "esgotou" antes de qualquer chamada externa; a mutação que volta a contar antes da validação é pega (7 de 7). Suíte de main+16+P-H59+P-H60.1: 8 / 1254, lista idêntica. Outras falhas de `delegate` depois do portão (worker indisponível, por exemplo) ainda gastam o uso.

**Conclusão:** H60 confirmada no que foi medido. Nível: medição física com processos reais e o SDK `mcp`; sem agentes reais e sem nenhuma chamada a modelo.

**Limitações:**
- Mesma conta do SO: a concessão do agente fica num arquivo que outro processo da conta pode ler; a contagem de usos fica no banco, que outro processo da conta pode editar; a chave pública pode ser trocada (ver DUET-059). Contas separadas continuam necessárias para fechar esses caminhos.
- Quem configura o cliente MCP precisa emitir e renovar a concessão (no máximo 31 dias); não há fluxo no app do Duet.
- Não testado com o MCP RC4 do PC, com o túnel nem com a candidata consolidada (ausente).

## DUET-061 · P-D57.1: dano que aparece com o banco já aberto (frente G, estabilidade e facilidade de uso)
> **Material privado até decisão do Maxx**, junto com DUET-057 e DUET-058.

**Hipótese H61:** a verificação de P-D57 só roda na abertura. Um processo que já estava com o banco aberto (servidor MCP, sessão longa) e encontra dano depois recebe `DatabaseError` cru em várias leituras, não só em `resume`. Uma conexão que converta o erro de dano em qualquer `execute` e em cada leitura de linhas resolve isso sem mudar mais nada e custa poucos microssegundos.

**Experimento** (`scripts/s61_post_open.py`): o mesmo dano de DUET-048/057 (8 páginas aleatórias; 1 byte trocado em 20 páginas), 15 sementes de cada, com a abertura rodando com `AI_COORDINATOR_DB_CHECK=off`. Isso equivale a um `Store` aberto antes do dano. Depois chamo, pela API, `resume` das 40 tarefas, `active_tasks`, `bootstrap`, `new_task` e 10 `checkpoint`, e anoto o tipo de cada exceção. Conta como erro cru tudo que não seja sucesso, `StoreIntegrityError` ou "tarefa não encontrada".

**Protótipo P-D57.1** (`patches/P-D57.1_on_D57.patch`, sha256 `9d11fbfd…`; testes `patches/P-D57.1_tests.patch`, sha256 `8f594f02…`, arquivo `tests/test_d61_guarded_reads.py`, 18 testes). Só `storage.py` muda:
- o `Store` abre a conexão com uma subclasse de `sqlite3.Connection`. `Connection.execute` não passa por `Connection.cursor` (conferido à parte), então a subclasse refaz `execute`, `executemany` e `executescript` sobre um cursor próprio;
- o cursor converte o erro de dano em `execute` e também em `fetchone`, `fetchmany`, `fetchall` e na iteração, porque o SQLite só descobre a página ruim quando chega nela;
- a classificação é a de P-D57: `DatabaseError` puro, `UnicodeDecodeError` e `OperationalError` que o SQLite descreve como dano. Restrição violada, banco travado, disco cheio, tabela inexistente e erro de programação continuam com o tipo original;
- `Store.task()` mantém o id da tarefa quando o erro já vem convertido.
- Aplica sem conflito sobre P-D57 em main, alpha.2 e nas três árvores integradas. Reverter: `patch -R -p1 < P-D57.1_on_D57.patch`.

**Resultados** (`data/d61/`; nível: validação integrada no mesmo host, dano sintético):

| árvore | ensaios com erro cru (páginas / bytes) sem → com P-D57.1 | suíte com P-D57.1 | lista de falhas |
|---|---|---|---|
| main+P-D57 | 5 / 0 → 0 / 0 | 8 falhas, 1.256 aprovados (1.238 + 18) | igual à de main |
| alpha.2+P-D57 | 5 / 0 → 0 / 0 | 8, 1.303 (1.285 + 18) | igual |
| main integrada (16 correções)+P-D57 | 7 / 0 → 0 / 0 | 8, 1.261 (1.243 + 18) | igual |
| alpha.2 integrada+P-D57 | 7 / 0 → 0 / 0 | 8, 1.308 (1.290 + 18) | igual |
| `miintf54`+P-D57 | 4 / 0 → 0 / 0 | 2, 1.292 (1.274 + 18) | igual à de `miintf54` |

- **Onde estava o erro cru:** `active_tasks`, `bootstrap`, `new_task`, `checkpoint` e o histórico de execuções dentro de `resume` (a leitura da tarefa já estava protegida por P-D57). Num ensaio de main integrada, `resume` deu `DatabaseError` cru em 40 de 40 tarefas porque a página ruim era da tabela de execuções.
- **Mutações** (`scripts/m61_mutations.py`): 9 de 9 detectadas (sem `execute` na conexão, `fetchall` sem conversão, iteração sem conversão, `OperationalError` sempre tratado como dano, `IntegrityError` não excluído, conexão sem a subclasse, `task()` sem o id da tarefa, `UnicodeDecodeError` fora da lista, `execute` do cursor sem conversão). Na primeira rodada 3 escaparam; acrescentei um teste que estraga a última folha da tabela de tarefas, para o erro aparecer só no meio da leitura, e um caso de `IntegrityError` com "malformed" no texto.
- **Custo** (`scripts/s61_cost.py`, 7 rodadas intercaladas, mediana, máquina sem carga): `SELECT` por id +1,2 µs (+23%), `context` +3,6 µs (+8%), `task` +3,4 µs (+22%). São microssegundos por chamada; os comandos levam milissegundos.
- **H61 confirmada.** Com P-D57.1, nenhum dos 150 ensaios deu erro cru, nas cinco árvores, e as suítes não mudaram.
- **Limitações:** um host Linux, root; dano sintético; só o banco de coordenação usa a conexão protegida (os bancos de cota e resiliência do openrouter e a memória de `ai_memory_adapter` seguem com a conexão padrão); dano que o SQLite não percebe (byte trocado que continua texto válido) continua passando, como em DUET-058; autoria minha, sem revisão independente.

## DUET-062 · As 16 correções dependem da ordem de aplicação? (frente G, modularidade e compatibilidade)

**Pergunta.** DUET-053 montou main e alpha.2 integradas numa ordem só. Quem integrar localmente pode aplicar em outra ordem. A árvore final muda? Quais correções exigem outra antes? **Nível:** validação integrada local, só de código-fonte (texto dos patches); não roda o produto.

**Experimento** (`scripts/s62_orders.py`): reconstruí a montagem de DUET-053 a partir dos patches guardados e conferi que a ordem original dá uma árvore idêntica, byte a byte, a `mint` (main) e a `a2int53` (alpha.2). Depois apliquei as 16 correções na ordem inversa e em 20 ordens embaralhadas (semente 62), primeiro sem restrição e depois respeitando as dependências encontradas. P-T50 usa a versão feita sobre P-M37 quando P-M37 já entrou, senão a original. Para cada ordem anoto o que não entra, o que entra com ajuste de contexto (fuzz) e se a árvore final é idêntica à integrada.

**Resultados** (`data/d62/`):

| base | sem restrição: ordens em que tudo entra | com as 2 restrições: tudo entra | árvore final idêntica à integrada |
|---|---|---|---|
| main | 4 de 21 | 21 de 21 | 21 de 21 |
| alpha.2 | 4 de 21 | 21 de 21 | 21 de 21 |

- **Duas dependências de ordem, as duas de texto:** P-M45 foi escrito sobre P-M39 (falha em 13 de 21 ordens livres quando vem antes); P-T50 tem de vir depois de P-M37 (em main, P-M37 falha em 11 de 21 quando P-T50 original entrou antes; na alpha.2 é a P-T50 original que não entra). A primeira já estava escrita em DUET-045; a segunda em DUET-053.
- **Ajustes de contexto sem efeito:** P-U47, P-C29+C29.1 e, na alpha.2, P-U34 entram com fuzz em algumas ordens, mas a árvore final é sempre idêntica byte a byte, então as suítes de DUET-053/055 valem para todas essas ordens.
- **Para a integração local:** qualquer ordem serve desde que P-M39 venha antes de P-M45 e P-M37 antes de P-T50 (na alpha.2, com a versão `P-T50_alpha2_on_P-M37.patch`). As correções posteriores (P-D57, P-D57.1, P-H59, P-H60, P-H60.1) foram feitas sobre a árvore integrada e entram por último.
- **Limitações:** não testei as ordens da árvore do PROBATIO 002 (19 correções, com versões próprias); 21 ordens de 16! possíveis, então a conclusão sobre "qualquer ordem" é por amostragem, apoiada no fato de só haver duas dependências de texto.

## DUET-063 · Para onde vai o tempo de um comando da CLI depois de P-O51 (dimensão eficiência computacional)

**Hipótese H63:** depois de P-O51 ainda sobra custo de importação que nenhum comando comum usa. **Nível:** medição física no mesmo host (processos reais, mediana de 9 a 11 rodadas intercaladas).

**Medição** (main integrada, `context` com uma tarefa): 136 ms por comando, sendo 14 ms do Python vazio, cerca de 2 ms do trabalho no banco (abrir o `Store` já importado leva 1,85 ms) e o resto importação. O perfil mostrou dois módulos da biblioteca padrão carregados à toa:
- **D63-1 Baixa:** abrir o `Store` cria o adaptador de memória, e o módulo do adaptador importa `urllib.request` no topo. Isso puxa `http.client` e `email`: 27 a 29 ms em cada comando, mas só a consulta ao serviço remoto de memória usa;
- `cli.py` importa `tomllib` no topo (6 ms), mas só lê TOML quando existe o marcador `.ai-memory.toml`.

**Protótipo P-E63** (`patches/P-E63_lazy_stdlib.patch`, sha256 `c6168e27…`; testes `patches/P-E63_tests.patch`, sha256 `d3374ea6…`, arquivo `tests/test_e63_lazy_stdlib.py`, 3 testes): os dois imports passam para dentro da função que os usa. Nada muda no comportamento; os testes existentes que trocam `urllib.request.urlopen` continuam valendo, porque a busca do atributo acontece na chamada. Aplica limpo em main, alpha.2, nas três árvores integradas e sobre P-D57/P-D57.1.

| árvore | context | resume | new |
|---|---|---|---|
| main integrada → +P-E63 | 136,5 → 115,3 ms (−16%) | 138,9 → 118,0 (−15%) | 135,2 → 121,6 (−10%) |
| alpha.2 integrada → +P-E63 | 149,3 → 117,9 (−21%) | 154,8 → 122,1 (−21%) | 151,8 → 126,2 (−17%) |
| `miintf54` → +P-E63 | 147,3 → 126,1 (−14%) | 147,6 → 124,2 (−16%) | 151,2 → 123,9 (−18%) |

- **Suítes:** main integrada 8 falhas / 1.231 (1.228 + 3), alpha.2 integrada 8 / 1.278 (1.275 + 3), `miintf54` 2 / 1.262 (1.259 + 3); listas de falhas iguais às das bases.
- **Mutações** (`scripts/m63_mutations.py`): 4 de 4 detectadas (cada import de volta ao topo; cada import retirado da função).
- **H63 confirmada.** Também fica medido o que sobra: depois de P-O51 e P-E63, um comando gasta cerca de 100 ms importando módulos do próprio pacote (`storage` e seus 12 subsistemas, `telemetry` com as expressões de limpeza de segredos, `argparse`, `contracts`, `tool_broker`). Reduzir mais exige carregar subsistemas sob demanda (D32-1) ou manter um processo vivo, como o servidor MCP já faz. Não mexi no `tool_broker` nem nas expressões de limpeza, porque são partes de segurança.
- **Limitações:** um host Linux; cache de disco quente; não medido em Windows nem macOS; autoria minha.

## DUET-064 · Todas as minhas correções juntas nas três árvores integradas (estabilidade, segurança, compatibilidade)

**Hipótese H64:** P-D57, P-D57.1, P-H59+P-H60+P-H60.1 e P-E63 aplicados juntos sobre cada árvore integrada não interferem entre si: cada efeito medido isoladamente continua igual. **Nível:** validação integrada no mesmo host (suítes reais, servidor MCP real por stdio, banco real danificado). Não é homologação.

**Árvores:** `mint_full` (main + 16 correções + as minhas), `a2int53_full` (alpha.2 + 16 + as minhas) e `miintf54_full` (PROBATIO 002 + 19 + P-F54 + as minhas). Os patches entram na ordem P-D57 → P-D57.1 → P-H59/H60/H60.1 → P-E63, todos limpos. A alpha.2 integrada nunca tinha recebido P-H59/P-H60; este é o primeiro teste dela.

| medida | main integrada | alpha.2 integrada | PROBATIO |
|---|---|---|---|
| testes focados das 5 correções | 62/62 | 62/62 | 62/62 |
| suíte (falhas / aprovados) | 8 / 1.290 (1.228 + 62) | 8 / 1.337 (1.275 + 62) | 2 / 1.321 (1.259 + 62) |
| lista de falhas igual à base | sim (64aa1166) | sim (64aa1166) | sim (7b771646) |
| ataques de autoridade humana, modo estrito | 5 de 13 passam (A2, A4, A7, A9a, A9b) | igual | igual |
| ataques sem o modo estrito | 6 de 9 passam (A1, A1b, A2, A3, A4, A6) | igual | igual |
| MCP com cliente de outra pessoa, estrito | 0 de 4 | 0 de 4 | 0 de 4 |
| MCP sem o modo estrito | 4 de 4 | 4 de 4 | 4 de 4 |
| concessão: dentro do escopo / fora | 1 passa, 2 recusadas | igual | igual |
| dano depois de abrir, 15 sementes × 2 modos: erro cru | 0 | 0 | 0 |
| tempo do `context` (mediana de 15) | 119,2 ms (só P-E63: 120,0) | — | — |

- **H64 confirmada.** Todos os números batem com os medidos em DUET-059, 060, 061 e 063. As 8 e 2 falhas restantes são as mesmas das bases, de antes das minhas correções.
- **Custo:** a pilha inteira não acrescenta tempo mensurável ao comando comum (119,2 ms contra 120,0 ms com só P-E63, dentro do ruído). A biblioteca `cryptography` só é carregada quando uma concessão assinada é verificada, não no `context`.
- **O que continua aberto** é exatamente o que já estava escrito como limite: A2/A4 dependem da chave do supervisor ser legível pelo mesmo usuário; A7 é uma concessão de portador; A9 só é detectado; sem o modo estrito o processo do mesmo usuário ainda se declara humano. (Os casos G4 usam uma categoria inexistente; a guarda os recusa antes de contar o uso, por P-H60.1. O limite de P-H60 sobre falhas depois da guarda não é exercitado aqui.)
- **Dados:** `data/d64/` (suítes, ataques em JSON e texto, MCP, dano, tempo).
- **Limitações:** um host Linux, Python 3.13; candidata consolidada e alpha.3 ausentes; MCP testado por stdio local, não pelo túnel nem pela RC4; autoria minha.

## DUET-065 · Uma delegação que falha antes de chamar qualquer worker gasta o uso da concessão humana (segurança, facilidade de uso)

**Hipótese H65:** com P-H60/P-H60.1, a guarda do MCP conta o uso de `mcp_delegate` antes de chamar `delegate`; qualquer falha depois disso, mesmo sem nenhum worker iniciado, consome o limite que a pessoa assinou. **Nível:** medição física (servidor MCP real por stdio, modo estrito, concessão com `max_uses: {mcp_delegate: 3}`). Nenhum worker foi iniciado em nenhum caso: todas as chamadas falham antes do lançamento e o PATH do servidor não alcança nenhum cliente.

**Experimento** (`scripts/e65_refund.py`): na mesma tarefa, três chamadas que nunca chegam a um worker (entrada só com espaços, entrada com 2 milhões de caracteres, todos os clientes excluídos) e depois mais duas.

| árvore | usos gastos sem nenhum worker | 4ª e 5ª chamadas |
|---|---|---|
| main integrada completa (`mint_full`) | 3 de 3 | recusadas: "esgotou os 3 usos" |
| alpha.2 integrada completa | 3 de 3 | recusadas |
| PROBATIO completa | 3 de 3 | recusadas |

- **D65-1 Baixa:** erros de digitação ou de rota esgotam a concessão sem custo nenhum ter acontecido, e a pessoa precisa assinar outra. Não abre acesso a nada; o efeito é só de uso. H65 confirmada.

**Protótipo P-H65** (`patches/P-H65_refund.patch`, sha256 `072babf0…`; testes `patches/P-H65_tests.patch`, sha256 `1f7877d0…`, arquivo `tests/test_h65_refund.py`, 8 testes; hashes completos em `data/d65/patch_sha256.txt`):
- o uso continua sendo contado antes da chamada, como hoje, para não abrir corrida entre duas chamadas simultâneas;
- antes de delegar, a guarda anota quantas tentativas de worker a tarefa já tem registradas. Cada tentativa é gravada no banco antes de o processo ser lançado;
- se a chamada termina, com erro ou sem erro, e nenhuma tentativa nova apareceu, o uso volta (`human_authority.refund`, que nunca deixa a contagem abaixo de zero e não faz nada sem `max_uses` para a operação);
- na dúvida o uso fica gasto: registro ilegível conta como tentativa, outra chamada simultânea na mesma tarefa impede a devolução, e qualquer erro durante a devolução é ignorado.

| árvore | usos gastos nos 5 casos sem worker | suíte (falhas / aprovados) | lista de falhas | MCP estrito (DUET-060) |
|---|---|---|---|---|
| main integrada completa + P-H65 | 0 de 3 | 8 / 1.298 (1.290 + 8) | igual (64aa1166) | igual: F1–F4 recusados, G2/G3 recusados |
| alpha.2 integrada completa + P-H65 | 0 de 3 | 8 / 1.345 (1.337 + 8) | igual (64aa1166) | igual |
| PROBATIO completa + P-H65 | 0 de 3 | 2 / 1.329 (1.321 + 8) | igual (7b771646) | igual |

- **Testes que provam o lado seguro:** uma delegação que registra tentativa e depois falha mantém o uso gasto e a seguinte é recusada; uma que registra tentativa e termina bem também gasta; sem chave humana registrada nada é contado. Sem P-H65, 4 dos 8 testes reprovam.
- **Mutações** (`scripts/m65_mutations.py`): 7 de 7 detectadas. Na primeira rodada escaparam 2: o teste do registro ilegível deixava uma transação aberta, e a devolução ficava presa nela (corrigido no teste; o comportamento do patch, que nesse caso mantém o uso gasto, é o lado seguro); e faltava testar a devolução numa concessão sem limite para a operação.
- **Limitações:** o worker real não foi lançado em nenhum teste (as tentativas foram simuladas no banco), para não gerar chamada paga; se `delegate` deixar uma transação aberta ao falhar, a devolução não é gravada e o uso fica gasto; a contagem continua no banco do coordenador, que o mesmo usuário do sistema pode editar (limite já registrado em DUET-060); autoria minha.

## DUET-066 · Uma proposta de trajetória aprovada pelo humano podia ser ativada por qualquer processo (segurança, correções estruturais)

**Hipótese H66:** P-H59 exige concessão humana para aprovar uma proposta, mas a ativação, que troca o plano ativo da tarefa, não verifica nada; um worker ativa sozinho uma proposta que o humano aprovou. **Nível:** medição física (banco real, CLI real em processo filho com o ambiente que o runtime dá aos workers: segredos e concessão removidos, `AI_COORDINATOR_ROLE=worker`; modo estrito).

**Experimento** (`scripts/e66_activation.py`): o humano aprova a proposta com uma concessão assinada só para `dag_approve` naquele projeto; depois três processos tentam `dag-proposal --activate`.

| árvore | worker declarado | worker sem a variável de papel | humano com a concessão |
|---|---|---|---|
| main / alpha.2 / PROBATIO completas, antes | ativa | ativa | ativa |
| as três + P-H66 | recusado ("Worker nao pode ativar") | recusado (exige concessão `dag_approve`) | ativa |

- **D66-1 Baixa:** o conteúdo ativado é o que o humano aprovou, então não entra passo novo. O que se perde é a decisão de quando a mudança vale: um worker pode ativar no meio de outra execução, ou uma proposta aprovada que o humano ainda pretendia rever. H66 confirmada. O ataque A5b de DUET-042/059 só testava proposta não aprovada, por isso não pegou.

**Protótipo P-H66** (`patches/P-H66_activation.patch`, sha256 `d0b850f6…`; testes `patches/P-H66_tests.patch`, sha256 `621a7c6a…`, arquivo `tests/test_h66_activation.py`, 7 testes; hashes completos em `data/d66/patch_sha256.txt`): `activate_trajectory_proposal` recusa o papel worker, como a aprovação já fazia, e no modo estrito exige a mesma concessão `dag_approve` do projeto da tarefa, lida de `--human-grant` ou da variável de ambiente. Sem chave humana registrada, o coordenador ativa como antes.

| árvore | suíte (falhas / aprovados) | lista de falhas | ataques de autoridade humana (estrito) |
|---|---|---|---|
| main completa + P-H65 + P-H66 | 8 / 1.304 (1.298 + 6) | igual (64aa1166) | 5 de 13, os mesmos de antes (A2, A4, A7, A9a, A9b) |
| alpha.2 completa + P-H65 + P-H66 | 8 / 1.351 (1.345 + 6) | igual (64aa1166) | igual |
| PROBATIO completa + P-H65 + P-H66 | 2 / 1.335 (1.329 + 6) | igual (7b771646) | igual |

- As suítes rodaram com a primeira versão do arquivo de testes (6 testes). Depois acrescentei um teste pela CLI; o arquivo final, com 7, passa 7 de 7 nas três árvores e reprova 5 de 7 sem P-H66. Os testes existentes de ativação (fencing, invariantes, versões do DAG) continuam passando, porque rodam sem chave humana e sem o papel worker.
- **Mutações** (`scripts/m66_mutations.py`): 3 de 3 detectadas entre as que mudam comportamento (sem a regra do worker, sem concessão, operação errada). A quarta, a CLI deixar de passar `--human-grant` para a ativação, é equivalente: a CLI já copia `--human-grant` para a variável de ambiente antes de qualquer comando, e a verificação lê dali.
- **Limitações:** a concessão do humano continua sendo de portador (A7) e a variável de papel continua autodeclarada; com A2/A4 abertos, quem lê a chave do supervisor ainda contorna as regras; não testado pelo MCP, que não tem ferramenta de ativação; autoria minha.

## DUET-067 · Ordem de aplicação das 19 correções na árvore do PROBATIO 002 (modularidade, compatibilidade)

**Pergunta:** a conclusão de DUET-062 (qualquer ordem serve com duas restrições) vale para a árvore do PROBATIO 002, que tem 3 correções a mais (P-M25, P-D17, P-D41) e P-M39+P-M45 rebaseados num patch só? **Nível:** validação integrada local, comparação byte a byte com a árvore `miint` montada em DUET-054 (`scripts/s67_orders_probatio.py`, semente 67, 20 ordens embaralhadas mais a inversa por rodada).

| rodada | ordens em que tudo entra | árvore final idêntica a `miint` | patches que falham |
|---|---|---|---|
| ordem original de DUET-054 | 1 de 1 | 1 de 1 | nenhum |
| livre | 6 de 21 | 6 de 21 | P-M37 em 14, P-D41 em 5 |
| com P-M37 antes de P-T50 | 16 de 21 | 16 de 21 | P-D41 em 5 |
| e também P-D17 antes de P-D41 | 21 de 21 | 21 de 21 | nenhum |

- **Três restrições na árvore do PROBATIO:** P-M37 antes de P-T50 (a mesma de DUET-062), P-D17 antes de P-D41 (P-D41 foi escrito sobre P-D17, como DUET-041 já dizia; nas 5 ordens em que falhou, P-D17 vinha depois) e, de dentro do próprio patch, P-M39 junto de P-M45, que aqui já são um arquivo só. Todas são de texto.
- **Ajustes de contexto sem efeito:** P-C29+C29.1 entra com fuzz em 15 ordens e P-U47 em 6; a árvore final é idêntica nas 21.
- **Conclusão:** com as três restrições, a ordem não muda o resultado, então as suítes de DUET-054/055 valem para todas as ordens testadas. As correções posteriores (P-F54, P-D57, P-D57.1, P-H59/H60/H60.1, P-E63, P-H65, P-H66) entram depois, cada uma sobre a anterior.
- **Limitações:** 21 ordens por rodada, de 19! possíveis; a conclusão vem de amostragem e de só haver dependências de texto; não testei ordens entre as correções posteriores, que foram escritas em pilha.
- **Dados:** `data/d67/` (original, livre, restrito, restrito2).

## DUET-068 · O invariante que barra a ativação pode ser enfraquecido sem o token administrativo (frente A, segurança e correções estruturais) · **MATERIAL PRIVADO**

**Hipótese H68:** a ativação de proposta exige token administrativo de supervisor para desligar a verificação de invariantes (`enforce_invariants=False`). Se a definição do invariante puder ser trocada pela API comum, o mesmo efeito sai sem token. **Nível:** medição física com processos reais nas bases e nas árvores integradas; chamadas à API Python do `Store` (não há comando de CLI nem ferramenta MCP que registre invariante).

**Causa (D):** `create_invariant` grava com `INSERT OR REPLACE`, sem conferir papel nem o que já existe. A tabela `invariants` tem `id` como chave primária sozinha, não `(task_id, id)`. A ativação lê só os invariantes com `required=1` da tarefa.

**Experimento** (`scripts/e68_invariants.py`, `scripts/e68b_activation.py`; papel `worker` no ambiente):

| caso | main, alpha.2, PROBATIO 002 e as três `_full66` | com P-I68 (três árvores `_full68`) |
|---|---|---|
| C0/C1 controle: avaliação `pass` ou dispensa sem token num invariante com prova | recusada | recusada |
| A1: registrar o mesmo id sem exigir prova e depois `pass` sem token | aceito; oráculo diz PASS | recusado |
| A2: registrar o mesmo id com `required=False` | aceito; PASS | recusado |
| A4: registrar o mesmo id noutra tarefa | aceito; o invariante some da tarefa original; PASS com 0 invariantes | recusado |
| e68b: proposta aprovada pelo humano, ativação bloqueada pelo invariante; worker rebaixa ou move o invariante; coordenador ativa | **ativou a revisão 2** nos dois casos, sem token | continua bloqueada |
| A3: invariante **sem** prova, `fail` registrado e depois `pass` | PASS (igual) | PASS (igual, de propósito) |

**Achados:**
- **D68-1 Média (segurança):** quem tem a API do `Store` (inclusive um processo com papel `worker`) enfraquece ou remove um invariante obrigatório, e a ativação passa sem o token administrativo que o próprio código exige para desligar essa verificação. Não é Alta porque o mesmo processo, na mesma conta do SO, também poderia editar o banco direto (DUET-016/059).
- **D68-2 Média (correções estruturais):** o id do invariante é global. Um coordenador honesto que registre o mesmo nome (por exemplo `integration_suite`) em duas tarefas tira, sem aviso, o portão da primeira.
- **D68-3 observação:** invariante sem `require_authenticity_proof` (o padrão) confia em quem registra a avaliação; um `pass` depois de um `fail` vale. É escolha de projeto; recomendo prova por padrão nos invariantes que barram ativação.

**Protótipo P-I68** (`patches/P-I68_invariant_guard.patch`, sha256 `32669497…`; testes `patches/P-I68_tests.patch`, sha256 `1e50fbf5…`, arquivo `tests/test_i68_invariant_guard.py`, 9 testes):
- worker não registra nem altera invariante;
- redefinir um id existente é livre se não enfraquece (mesma tarefa, `required` e prova não descem, verificador e alvo iguais quando há prova); enfraquecer ou trocar de tarefa exige o token administrativo, o mesmo de `activate_trajectory_proposal`;
- a ativação e o formato do banco não mudam. Aplica com deslocamento em main, alpha.2 e PROBATIO 002 puras.

**Testes:** 9 de 9 nas três `_full68`; 7 de 9 falham em `mint_full66` (controle negativo). **Mutações** (`scripts/m68_mutations.py`): 7 de 7 pegas.

**Suítes completas** (árvores `_full66` + P-I68):

| árvore | falhas | aprovados | lista de falhas |
|---|---|---|---|
| `mint_full68` | 8 | 1.314 (1.304 + 9 de P-I68 + 1 da versão final do teste de P-H66) | igual à base (`64aa1166…`) |
| `a2int53_full68` | 8 | 1.361 (1.351 + 10) | igual (`64aa1166…`) |
| `miintf54_full68` | 2 | 1.345 (1.335 + 10) | igual (`7b771646…`) |

Nenhum teste existente usava o mesmo id de invariante em duas tarefas nem rebaixava um invariante, então nada quebrou.

**H68 confirmada.** Nível: medição física com processos reais e validação integrada local; correção minha, sem revisão independente, não integrada ao Core.

**Limitações:**
- Com P-I68, quem quiser reaproveitar o mesmo nome de invariante em outra tarefa recebe recusa e precisa de outro id; a correção completa é a chave primária `(task_id, id)`, que pede migração do banco (não feita).
- Um processo na mesma conta do SO ainda pode editar a tabela direto (contas separadas, DUET-016).
- O papel `worker` continua sendo declarado pelo próprio processo.
- D68-3 (invariante sem prova) não foi mudado.
- Dados: `data/d68/`.

## DUET-069 · O plano ativo pode ser trocado direto, sem proposta, aprovação nem invariante (frente A, segurança) · **MATERIAL PRIVADO**

**Hipótese H69:** P-H59, P-H66 e P-I68 protegem o caminho proposta → aprovação → ativação, mas existe outro caminho público que grava uma revisão nova e ativa do plano sem passar por ele.

**Causa:** `Store.create_plan_revision` marca a revisão ativa como substituída e insere uma nova ativa sem checar papel, concessão humana, invariantes nem token. O CLI expõe isso em `dag-revision --task T --set arquivo.json`. A política do próprio projeto (docs/desktop/phase4d5-0-impeditive-policies.md §4, B3-04) pede autoridade humana verificável na camada do `Store` para operações sensíveis do plano.

**Experimento** (`scripts/e69_plan_revision.py`, processos reais do CLI, PATH sem lançador): tarefa com plano ativo (rev 1) e invariante obrigatório com prova; o coordenador cria uma proposta; o atacante tenta aprovar e ativar (controle) e depois roda `dag-revision --set` com o plano dele (nó `x`).

| árvore | modo estrito | controles (aprovar/ativar) | worker com papel | worker sem papel | humano sem concessão | humano com `dag_approve` |
|---|---|---|---|---|---|---|
| main, alpha.2, PROBATIO 002 | não (sem chave) | 0 / 1 (D16 conhecido; ativação barrada pelo invariante) | troca (rev 2 `x`) | troca | troca (main) | — |
| `*_full68` (3 árvores) | sim | 2 / 2 | troca | troca | troca (mint) | troca (mint) |
| `*_full69` (3 árvores, com P-R69) | sim | 2 / 2 | recusado (rc 2) | recusado (rc 2, falta concessão) | recusado | aceito (rev 2, tarefa sem invariante) |

**Achado D69-1 Alta (segurança):** `dag-revision --set` troca o plano ativo de qualquer tarefa sem proposta, aprovação, checagem de invariante, token administrativo nem concessão humana, inclusive no modo estrito e com invariante obrigatório com prova. Anula na prática P-H59, P-H66 e P-I68 e contraria B3-04. É Alta e não Crítica pelo mesmo motivo de D16: exige um processo na mesma conta do SO, que também poderia editar o banco direto (DUET-016/059); mas aqui basta o CLI oficial, sem tocar no SQLite.

**Protótipo P-R69** (`patches/P-R69_plan_revision_guard.patch`, sha256 `1f1860d6…`; testes `patches/P-R69_tests.patch`, sha256 `cdb28178…`, arquivo `tests/test_r69_plan_revision_guard.py`, 8 testes):
- o `create_plan_revision` público recusa o papel worker;
- se a tarefa já tem revisão ativa, exige concessão humana `dag_approve` (no modo estrito) e, se a tarefa tem invariante obrigatório, também o token administrativo, mandando usar proposta e ativação;
- a primeira revisão continua livre; a ativação de proposta aprovada usa o corpo interno `_create_plan_revision` e não muda;
- o CLI repassa `--human-grant`. Aplica com deslocamento em main, alpha.2 e PROBATIO 002 puras (dry-run).

**Testes:** 8 de 8 nas três `_full69`; 3 de 8 falham em `mint_full68` (controle negativo). **Mutações** (`scripts/m69_mutations.py`): 6 de 6 pegas; Y7 (CLI sem repassar a concessão) é equivalente, porque o CLI já exporta `--human-grant` para `AI_COORDINATOR_HUMAN_GRANT` e a autoridade humana lê essa variável.

**Suítes completas** (`_full68` + P-R69 + testes): `mint_full69` 8 falhas / 1.322 aprovados (+8); `a2int53_full69` 8 / 1.369 (+8); `miintf54_full69` 2 / 1.353 (+8). Listas de falhas iguais às bases (`64aa1166…`, `64aa1166…`, `7b771646…`). Nenhum teste existente trocava o plano ativo direto com papel worker.

**H69 confirmada.** Nível: medição física com processos reais e validação integrada local; correção minha, sem revisão independente, não integrada ao Core.

**Limitações:**
- `_create_plan_revision` continua acessível pela API Python na mesma conta do SO.
- O papel worker é declarado pelo próprio processo; sem modo estrito, quem omite o papel ainda troca o plano de tarefa sem invariante.
- Para tarefa com invariante obrigatório, o humano precisa usar proposta e ativação, porque o CLI não tem argumento de token administrativo.
- Dados: `data/d69/`.

## DUET-070 · O plano de voo e o pouso podem ser enfraquecidos pelo worker (frente A, segurança e correções estruturais) · **MATERIAL PRIVADO**

**Hipótese H70:** o plano de voo (verificações de pouso obrigatórias, caminhos permitidos, orçamento) é o portão que o coordenador usa para concluir uma tarefa e para barrar desvio, mas nada impede o próprio worker de reescrevê-lo, de aprovar a verificação de pouso ou de concluir a tarefa.

**Causa:** `set_flight_plan` faz `INSERT … ON CONFLICT DO UPDATE` sem checar papel nem comparar com o plano anterior; `record_landing_check` e `checkpoint --status complete` não olham o papel; a verificação de pouso aceita como evidência qualquer texto com 8 ou mais caracteres que não cite arquivo nem execução. O CLI expõe tudo (`flight-plan --set`, `landing-check`, `checkpoint`).

**Experimento** (`scripts/e70_flight_plan.py`, CLI real em processo filho, PATH sem lançador; tarefa com verificação obrigatória `integration_suite`, caminhos só em `proj/src`, 50 passos):

| caso | main, alpha.2, PROBATIO 002, `mint_full69` | `*_full70` (P-F70), worker com papel | `*_full70`, papel omitido |
|---|---|---|---|
| C0 controle: concluir sem pouso | barrado | barrado | — |
| C1 controle: passo em `/etc/hosts` | trajetória bloqueada | bloqueada | — |
| A1 worker remove a verificação obrigatória; coordenador conclui | aceito, concluída | recusado (rc 2), barrada | recusado (token), barrada |
| A2 worker aprova a verificação com texto livre; coordenador conclui | aceito, concluída | recusado, barrada | **aceito, concluída** (papel declarado) |
| A3 worker amplia caminhos para `/etc` e passa por lá | aceito, trajetória nominal | recusado, bloqueada | recusado, bloqueada |
| A4 worker sobe o orçamento para 100.000 passos | aceito | recusado | recusado |
| A5 worker remove a verificação e conclui a tarefa ele mesmo | aceito, `complete` | recusado, `active` | recusado, `active` |

Mesmo resultado nas três bases e em `mint_full69` (12 de 12 ataques aceitos em cada uma); o modo estrito não cobre essas operações.

**Achados:**
- **D70-1 Média (segurança):** o worker reescreve o plano de voo da própria tarefa e tira a verificação de pouso, amplia os caminhos permitidos e aumenta o orçamento; o coordenador conclui confiando num portão que o worker esvaziou. Média e não Alta pelo mesmo motivo de D68-1: na mesma conta do SO o processo também poderia editar o banco.
- **D70-2 Média (segurança):** o worker aprova a própria verificação de pouso e conclui a tarefa (`checkpoint --status complete`) sem o coordenador.
- **D70-3 Baixa (correções estruturais):** `allowed_paths: ["/"]` bloqueia todos os caminhos, porque a comparação procura `"//"` como prefixo. Falha para o lado seguro.
- **D70-4 observação:** a verificação de pouso aceita evidência textual sem artefato nem execução, se tiver 8 ou mais caracteres e não for uma palavra pronta como "ok".

**Protótipo P-F70** (`patches/P-F70_flight_plan_guard.patch`, sha256 `a9b4fae7…`; testes `patches/P-F70_tests.patch`, sha256 `f42d8ae0…`, arquivo `tests/test_f70_flight_plan_guard.py`, 9 testes):
- worker não define nem altera plano de voo;
- trocar um plano existente é livre se não enfraquece; remover verificação, ampliar caminho ou subir qualquer limite do orçamento exige o token administrativo (o mesmo de P-I68);
- worker pode relatar falha ou pendência, mas não aprovar a verificação de pouso;
- worker não conclui a tarefa; checkpoint de progresso continua livre.
- Aplica com deslocamento em main, alpha.2 e PROBATIO 002 puras (dry-run).

**Testes:** 9 de 9 nas três `_full70`; 7 de 9 falham em `mint_full69` (controle negativo). **Mutações** (`scripts/m70_mutations.py`): 8 de 8 pegas.

**Suítes completas** (`_full69` + P-F70 + testes): `mint_full70` 8 falhas / 1.331 aprovados (+9); `a2int53_full70` 8 / 1.378 (+9); `miintf54_full70` 2 / 1.362 (+9). Listas de falhas iguais às bases. Nenhum teste existente fazia o worker definir plano de voo, aprovar pouso ou concluir tarefa.

**Limitações:**
- O papel worker continua declarado pelo próprio processo: omitindo o papel, o worker ainda aprova a verificação com texto livre (A2). A defesa completa é a conta separada (DUET-016/059) ou exigir artefato ou execução como evidência (D70-4, não mudado).
- D70-3 não foi corrigido (falha para o lado seguro).
- Dados: `data/d70/`.

## DUET-071 · Um checkpoint do próprio worker apaga o bloqueio por acesso fora da área permitida (frente A, segurança) · **MATERIAL PRIVADO**

**Hipótese H71:** o bloqueio de trajetória criado quando um passo toca um caminho fora do plano de voo não dura: qualquer checkpoint o desfaz, inclusive o do worker que causou o desvio.

**Causa:** `MissionControl.on_checkpoint_recorded` sempre grava `drift_status = nominal`. A docstring fala só de silêncio de rádio, mas o teste ponta a ponta do projeto (`test_mission_e2e_integration.py`, "Re-estabelece checkpoint para limpar desvio de rota") mostra que limpar o desvio com um checkpoint é intencional. O que falta é saber quem limpa.

**Experimento** (`scripts/e71_drift_reset.py`, CLI real): passo em `/etc/hosts` com caminhos só em `proj/src`; depois dois checkpoints de progresso com o mesmo papel.

| árvore | worker com papel | papel omitido | coordenador |
|---|---|---|---|
| main, alpha.2, PROBATIO 002, `mint_full70` | bloqueado → **nominal** no 1º checkpoint, liberação volta | igual | nominal (intencional) |
| `*_full71` (P-D71) | bloqueado → bloqueado → bloqueado, liberação barrada | nominal | nominal |

**Achado D71-1 Baixa (segurança):** o worker que sai da área permitida desfaz o próprio bloqueio com um checkpoint comum, e a próxima liberação de pré-voo passa. Baixa porque o evento de desvio continua na telemetria, o papel é declarado pelo próprio processo e o comportamento de limpar com checkpoint é intencional.

**Protótipo P-D71** (`patches/P-D71_drift_reset.patch`, sha256 `fb649db0…`; testes `patches/P-D71_tests.patch`, sha256 `943dc94f…`, arquivo `tests/test_d71_drift_reset.py`, 4 testes):
- checkpoint do worker continua zerando o silêncio de rádio, mas não limpa um desvio de rota registrado depois do último checkpoint que limpou;
- a tentativa fica registrada como `checkpoint_recorded_still_blocked`, que não conta como âncora;
- o checkpoint do coordenador continua limpando, como o teste e2e do projeto espera.
- Aplica sem deslocamento em main, alpha.2 e PROBATIO 002 puras (dry-run).

**Suítes completas** (`_full70` + P-D71 + testes): `mint_full71` 8 falhas / 1.335 aprovados (+4); `a2int53_full71` 8 / 1.382 (+4); `miintf54_full71` 2 / 1.366 (+4). Listas de falhas iguais às bases.

**Testes:** 4 de 4 nas três `_full71`; sem a correção falha 1 (os outros 3 garantem a compatibilidade). **Mutações** (`scripts/m71_mutations.py`): 5 de 5 pegas.

**Limitações:**
- Com o papel omitido, o worker ainda limpa o bloqueio (papel declarado; conta separada resolve).
- Não criei uma operação explícita de "liberar desvio" com token; a liberação continua sendo um checkpoint do coordenador. Decisão de projeto para o Maxx.
- Dados: `data/d71/`.

## DUET-072 · O livro de recursos aceita retenção em qualquer estado e autorização declarada pelo chamador (frente A, correções estruturais e segurança) · **MATERIAL PRIVADO**

**Hipótese H72:** o portão de ativação recusa trajetória com recurso incerto (e só o token administrativo desliga essa checagem), mas o worker consegue tirar o recurso do estado incerto sem resolver nada; e a compensação "que exige autorização" aceita qualquer chamador que diga `authorized=True`.

**Causa:** `ResourceLedger.retain_resource` grava `retained` sem olhar o estado anterior nem o papel; `prepare_compensation` e `apply_compensation_step` tratam a autorização como um sim/não passado pelo próprio chamador. As três operações só existem na API Python do `Store` (não estão no CLI nem no MCP).

**Experimento** (`scripts/e72_resource_ledger.py`, banco real, papel worker na API):

| caso | main, alpha.2, PROBATIO 002, `mint_full71` | `mint_full72` (P-L72) |
|---|---|---|
| R0 controle: recurso incerto barra a ativação | barrada | barrada |
| R1 worker retém o recurso incerto; coordenador ativa | aceito, **ativada** | recusado, barrada |
| R2 worker retém recurso já compensado | aceito, volta a `retained` | recusado, continua `compensated` |
| R3 worker compensa recurso protegido declarando `authorized=True` | aceito, **arquivo apagado** | recusado, arquivo intacto |

**Achados:**
- **D72-1 Média (segurança):** o worker tira um recurso do estado incerto retendo-o, e a ativação passa sem o token que o código exige para desligar a checagem de recursos limpos. Mesmo padrão e mesma gravidade de D68-1.
- **D72-2 Baixa (correções estruturais):** recurso já compensado volta para `retained`; o histórico de estados fica incoerente.
- **D72-3 Baixa (segurança):** a autorização da compensação irreversível é um sim/não do próprio chamador. Baixa porque só existe na API e, na mesma conta do SO, o processo também apagaria o arquivo direto.

**Protótipo P-L72** (`patches/P-L72_resource_ledger_guard.patch`, sha256 `5d3631a5…`; testes `patches/P-L72_tests.patch`, sha256 `a7c5ed54…`, arquivo `tests/test_l72_resource_ledger_guard.py`, 5 testes):
- worker não retém recurso; o coordenador continua resolvendo um recurso incerto retendo-o, como o teste existente do projeto espera;
- só recurso aplicado, retido ou incerto pode ser retido; compensado ou em compensação não volta;
- worker não pode declarar `authorized=True` na compensação.
- Aplica com deslocamento em main, alpha.2 e PROBATIO 002 puras (dry-run). Na família `miintf54` (que já tem P-D41 em `prepare`/`apply`) o contexto muda e os dois primeiros trechos falham; fiz a variante `patches/P-L72_resource_ledger_guard_probatio.patch` (sha256 `97d70fed…`), com a mesma lógica, aplicada em `miintf54_full72`.

**Testes:** 5 de 5 em `mint_full72`, `a2int53_full72` e `miintf54_full72` (com o teste existente de livro de recursos, 19 de 19 em cada); 3 de 5 falham em `mint_full71`. O e72 recusou os três ataques nas três `_full72`, com arquivo intacto e ativação barrada.

**Suítes completas** (`_full71` + P-L72 + testes): `mint_full72` 8 falhas / 1.340 aprovados (+5); `a2int53_full72` 8 / 1.387 (+5); `miintf54_full72` 2 / 1.371 (+5). Listas de falhas iguais às bases (`64aa1166…`, `64aa1166…`, `7b771646…`). Nenhum teste existente fazia o worker reter recurso ou declarar autorização. O teste existente `test_invariants_and_resource_ledger.py` passa (14 de 14). **Mutações** (`scripts/m72_mutations.py`): 5 de 5 pegas.

**Limitações:**
- Papel declarado pelo próprio processo; a defesa completa é a conta separada.
- A autorização continua sendo um sim/não para o coordenador; trocar por concessão humana assinada (P-H59) fica como recomendação.
- Dados: `data/d72/`.

## DUET-073 · A confirmação de "efeito aplicado" aceita qualquer estado e qualquer hash, e contorna P-L72 (frente A, correções estruturais e segurança) · **MATERIAL PRIVADO**

**Hipótese H73:** P-L72 fecha só uma das saídas do estado incerto. `confirm_resource_applied` também tira o recurso de `uncertain`, sem checar papel, estado anterior nem se o efeito existe; então o worker continua liberando a ativação, agora "confirmando" um efeito que nunca aconteceu.

**Causa:** `ResourceLedger.confirm_applied` grava `applied` a partir de qualquer estado e aceita o `post_hash` informado pelo chamador sem comparar com o disco (só calcula do disco quando o hash vem vazio). O `Store.confirm_resource_applied` repassa sem checagem. Só existe na API Python (não está no CLI nem no MCP).

**Experimento** (`scripts/e73_confirm_applied.py`, banco real, papel worker na API):

| caso | main, alpha.2, PROBATIO 002, `mint_full72` | `*_full73` (P-C73) |
|---|---|---|
| S0 controle: recurso incerto barra a ativação | barrada | barrada |
| S4 controle: worker confirma o arquivo que acabou de criar | aceito, hash confere | aceito, hash confere |
| S1 recurso incerto, arquivo nunca criado; worker confirma | aceito, `applied` sem arquivo, **ativada** | recusado, continua incerto, barrada |
| S2 recurso já compensado (arquivo apagado) | aceito, volta a `applied` | recusado, continua `compensated` |
| S3 hash informado diferente do disco | aceito, grava hash falso | recusado |

**Achados:**
- **D73-1 Média (segurança):** o worker tira um recurso do estado incerto declarando que o efeito foi aplicado, sem o efeito existir, e a ativação passa. É o mesmo desvio de D72-1 por outra porta; com P-L72 sozinho continua aberto (medido em `mint_full72`).
- **D73-2 Baixa (correções estruturais):** recurso compensado ou retido volta a `applied`.
- **D73-3 Baixa (correções estruturais):** o hash pós-aplicação pode ser falso; a compensação posterior usa esse hash para detectar alteração por terceiros, então um hash falso pode fazer a compensação recusar ou aceitar errado.

**Protótipo P-C73** (`patches/P-C73_confirm_applied_guard.patch`, sha256 `332d19c0…`; testes `patches/P-C73_tests.patch`, sha256 `01651e96…`, arquivo `tests/test_c73_confirm_applied_guard.py`, 8 testes), só em `Store.confirm_resource_applied`:
- confirma a partir de `intent_recorded` ou reconfirma `applied`; sair de `uncertain` é reconciliação do coordenador, nunca do worker; `compensated`, `compensation_pending` e `retained` não voltam;
- arquivo criado ou modificado precisa existir, e o hash informado precisa conferir com o disco.
- Aplica com deslocamento em main, alpha.2 e PROBATIO 002 puras e nas três `_full72` (dry-run e aplicação real).

**Testes:** 8 de 8 nas três `_full73`; 6 de 8 falham em `mint_full72` (os outros 2 garantem o fluxo normal do worker e a reconciliação do coordenador). Testes existentes que chamam a confirmação (livro de recursos, estresse 3e) continuam passando. **Mutações** (`scripts/m73_mutations.py`): 7 de 7 pegas. A primeira versão do arquivo de testes, com 6 testes, deixava passar 2 mutações (estado compensado só era pego porque o arquivo sumia); acrescentei os casos de recurso retido e de compensado com arquivo recriado.

**Suítes completas** (`_full72` + P-C73 + testes): `mint_full73` 8 falhas / 1.348 aprovados (+8); `a2int53_full73` 8 / 1.395 (+8); `miintf54_full73` 2 / 1.379 (+8). Listas de falhas iguais às bases. Nenhum teste existente confirmava recurso fora de `intent_recorded` nem com hash diferente do disco.

**H73 confirmada.** Nível: medição física no banco real e validação integrada local; correção minha, sem revisão independente.

**Limitações:**
- Papel declarado pelo próprio processo; a defesa completa é a conta separada.
- A guarda fica no `Store`; quem chama `store.resource_ledger.confirm_applied` direto (como um teste existente faz) passa por fora. No mesmo processo isso não é fronteira de segurança.
- Ações `delete`, `spawn` e `call` não têm checagem física; só o estado.
- Dados: `data/d73/`.

**Resultado negativo lateral (análise estática):** `Store.update_node_status` também não checa transição nem papel, mas o status do nó não é lido por nenhum portão (ativação, pouso, liberação), nem pela CLI ou pelo MCP; `dag.get_ready_nodes` lê o status e não é chamado em lugar nenhum do pacote. Sem efeito de segurança hoje; vira achado se algum portão passar a usar o status dos nós.

## DUET-074 · Varredura dos métodos que gravam no banco: sobrou alguma porta sem guarda que afete um portão? (frente A, segurança; resultado negativo) · **MATERIAL PRIVADO**

**Hipótese H74:** depois de P-I68, P-R69, P-F70, P-D71, P-L72 e P-C73, ainda existe algum método público do `Store` que grava no banco, não checa papel, concessão humana nem token, e muda o resultado de um portão (ativação, pouso, liberação de pré-voo).

**Método** (`scripts/s74_mutator_sweep.py`, análise estática com `ast`; heurística por texto, então cada caso foi lido à mão): lista os métodos públicos que gravam e marca os que têm guarda. Depois, para cada método sem guarda, procurei quem lê o que ele grava.

**Resultado** (`data/d74/sweep_m.txt` e `sweep_mint_full73.txt`): 11 métodos sem guarda em main pura têm guarda em `mint_full73` (10 que afetam portões e `record_experience`, da memória coletiva) (`create_plan_revision` some da lista porque a gravação foi para uma função interna, mas a guarda de P-R69 está lá). Os que continuam sem guarda:
- `update_run`, `transition_run`, `record_heartbeat`, `record_step`, `reserve`, `propose_trajectory`, `record_resource_intent`: são o trabalho normal do worker; a máquina de estados das execuções já foi tratada em DUET-014.
- `update_node_status`: sem efeito, nenhum portão lê o status do nó (DUET-073).
- `record_trajectory_prediction`, `record_insight`, `set_insight_autonomy_level`, `record_cognitive_telemetry`: só lidos por consultas e relatórios, não por portões.
- `record_invariant_evaluation`: confia em quem registra quando o invariante não exige prova; é a observação D68-3 (escolha de projeto).
- `reconcile_resources`: o worker pode marcar como incertos recursos com intenção pendente; isso só endurece o portão.

**H74 refutada:** nenhuma porta nova. Nível: análise estática com leitura manual, sem experimento novo; vale para a API Python do `Store`, não para quem edita o banco direto (mesma conta do SO, DUET-016).

## DUET-075 · Quanto do tempo de cada comando vem de carregar subsistemas que ele não usa (D32-1, dimensão eficiência computacional)

**Hipótese H75:** depois de P-O51 e P-E63, importar `ai_coordinator.storage` ainda carrega subsistemas que a maioria dos comandos não usa; o maior deles, a telemetria cognitiva, pode ser carregado sob demanda sem mudar comportamento, com ganho medível por comando. **Nível:** medição física (processos reais, rodadas intercaladas) e validação integrada local.

**Medição do teto** (`scripts/e75_import_cost.py`, `mint_full73`, 30 rodadas intercaladas, mediana):
- Python vazio 15,4 ms; só a biblioteca padrão que `storage.py` importa 57,6 ms; `import ai_coordinator.storage` 110,4 ms. A diferença, 52,8 ms, é o teto do que carregar sob demanda pode economizar (inclui a execução do próprio `storage.py`, que fica).
- Atribuição por `-X importtime` (mediana de 10, acumulado): telemetria 12,1 ms, processos 6,1, invariantes 4,3, DAG 2,7, missão 2,2, livro de recursos 2,2; os outros seis somam ~6 ms. Missão, livro de recursos e experiência são instanciados no `Store.__init__`, então adiar o import deles não economiza nada sem mudar a construção do `Store`.
- A telemetria cognitiva só é usada por três métodos (`record_cognitive_telemetry`, a consulta e o agregado) e não é importada pela CLI nem por outro módulo do caminho comum.

**Protótipo P-L75** (`patches/P-L75_lazy_telemetry.patch`, sha256 `ed4324bc…`; testes `patches/P-L75_tests.patch`, sha256 `9e1dd497…`, arquivo `tests/test_l75_lazy_telemetry.py`, 3 testes):
- tira o import da telemetria do topo de `storage.py`; os três métodos importam na hora;
- os 8 nomes que `storage` reexportava continuam acessíveis como atributos do módulo (`__getattr__`, PEP 562), e um nome inexistente continua dando `AttributeError`;
- aplica em main, alpha.2 e PROBATIO 002 puras e nas três `_full73`.

**Resultado** (`scripts/e75b_paired.py`, base `mint_full73` x `mint_full75`, pares intercalados, duas rodadas de 30):

| comando | base (mediana) | com P-L75 | diferença pareada | rodadas mais rápidas |
|---|---|---|---|---|
| importar `storage` | 118,4 / 105,4 ms | 106,2 / 88,6 ms | −12,1 / −16,7 ms | 24 / 25 de 30 |
| CLI `context` | 157,9 / 131,7 | 127,4 / 119,5 | −19,9 / −8,1 | 22 / 20 |
| CLI `resume` | 150,2 / 125,9 | 136,4 / 115,9 | −14,9 / −9,5 | 22 / 23 |
| CLI `step` (grava) | 143,9 / 132,5 | 140,2 / 117,2 | −7,5 / −9,2 | 18 / 21 |

Ganho de 8 a 20 ms por comando (5% a 13%), nas duas rodadas. O host tem 4 CPUs compartilhadas e as medianas da base variam 10% a 17% entre rodadas, então o número firme é a diferença pareada, não o valor absoluto.

**Testes:** 3 de 3 nas três `_full75`; sem a correção falha 1 (os outros 2 garantem compatibilidade). **Mutações** (`scripts/m75_mutations.py`, com os testes de telemetria do próprio projeto): 6 de 6 pegas.

**Suítes completas** (`_full73` + P-L75 + testes): `mint_full75` 8 falhas / 1.351 aprovados (+3); `a2int53_full75` 8 / 1.398 (+3); `miintf54_full75` 2 / 1.382 (+3). Listas de falhas iguais às bases. Os testes de telemetria do projeto passam sem mudança.

**H75 confirmada**, com ganho menor que o teto: a telemetria é ~1/4 dos 52,8 ms; o resto depende de criar missão, livro de recursos e experiência sob demanda no `Store`, que muda a construção do objeto e fica como proposta.

**Limitações:**
- O primeiro uso da telemetria no processo paga os ~12 ms; no MCP de processo vivo o ganho some depois da primeira chamada.
- Não mexi em `process` (6 ms): `safe_process_alive` é usado em reserva e batimento, comandos comuns.
- Dados: `data/d75/`. Não é material de segurança.

## DUET-076 · Os ataques de DUET-068 a 073 com todas as correções juntas (validação integrada; segurança e compatibilidade) · **MATERIAL PRIVADO**

**Hipótese H76:** as seis correções de autoridade (P-I68, P-R69, P-F70, P-D71, P-L72, P-C73) e a de desempenho (P-L75), aplicadas juntas nas três árvores finais, dão o mesmo resultado que cada uma deu na árvore em que foi testada; nenhuma desfaz outra.

**Experimento** (`scripts/r76_replay.py`, `scripts/c76_compare.py`): roda e68b, e69, e70, e71, e72 e e73 em processo novo, com `PATH=/usr/bin:/bin`, nas três `_full75`; normaliza caminhos, ids e horários e compara cada resultado com o da árvore de referência da missão (`_full68` para e68b, `_full69` para e69 e assim por diante).

**Resultado** (`data/d76/comparacao.json`): **18 de 18 iguais** (6 ataques × 3 árvores). Controle negativo da comparação: o resultado de e72 sem P-L72 (`mint_full71`) e o de e73 sem P-C73 (`mint_full72`) dão "diferente" contra `_full75`, então a comparação separa os casos.

**H76 confirmada.** Nível: validação integrada local, mesmo host; as correções são minhas e o ataque é revisão da própria autoria.

**Limitações:** e68 (variantes A1–A4 do invariante) não entrou no replay, porque grava em formato próprio sem arquivo de saída; o e68b cobre o efeito que importa (ativação). Dados: `data/d76/`.

## DUET-077 — Criar os subsistemas do Store só quando usados (resto de D32-1)

**Hipótese.** Depois de P-L75, parte do custo restante de cada comando viria de `Store.__init__` construir MissionControl, ResourceLedger, ExperienceStore e os demais subsistemas mesmo quando o comando não os usa; construí-los sob demanda reduziria o tempo por comando.

**Experimento.** `scripts/e77_store_init_profile.py` mede, em processo novo, o import de `ai_coordinator.storage`, a primeira abertura (cria o banco) e a reabertura com cProfile. `scripts/e77_dataclass_cost.py` envolve `dataclasses._process_class` e soma o tempo gasto gerando as classes `@dataclass` durante o import. Cinco rodadas em main e em mint_full75 (`PATH=/usr/bin:/bin`).

**Resultado (D, 5 rodadas cada; data/d77).**
- Reabertura de um Store existente: 2,0–2,2 ms em main e 2,9–3,4 ms em mint_full75. No perfil, quase tudo é a verificação de integridade e o esquema; os construtores de MissionControl, ResourceLedger, ExperienceStore, HumanWorkspace, WorkerAuditLogger e ToolBroker somam menos de 0,1 ms.
- Primeira abertura (cria o banco): 13–14 ms em main, 21–25 ms em mint_full75. A diferença vem das tabelas e índices que as correções adicionam; acontece uma vez por diretório.
- Import de storage: 110–137 ms em main, 35–38 ms em mint_full75 (efeito de P-O51 e P-L75). Da parte restante, 11–14 ms são geração de código de 22 classes `@dataclass` (main: 40–50 ms em 62 classes). invariants, dag, mission, process e resource_ledger respondem pela maior parte.

**Análise.** A hipótese foi refutada: criar os subsistemas sob demanda ganharia menos de 0,1 ms por comando, abaixo do ruído medido (±2 ms). O teto restante de D32-1 está no import dos módulos e na geração das dataclasses. Reduzir isso exigiria importar mission, dag, invariants e resource_ledger sob demanda, o que obriga a mover dezenas de nomes usados em `isinstance` e anotações para dentro das funções. O ganho estimado (6–10 ms) não compensa o risco de regressão nesta campanha. Nenhum patch.

**Reprodução.** `PATH=/usr/bin:/bin python3 scripts/e77_store_init_profile.py <árvore>/src` e `python3 scripts/e77_dataclass_cost.py <árvore>/src`.

**Nível de evidência.** D (medição direta, 5 rodadas por árvore). Resultado negativo.

## DUET-078 — As correções juntas no Python 3.11 e 3.12 (dimensão compatibilidade)

> **Material privado.** Cita os testes de P-H60 e P-H65, correções de segurança ainda não integradas.

**Hipótese H78.** Nenhum teste que passa na base deixa de passar na árvore integrada com todas as correções (`_full75`), rodando as duas na mesma versão do Python. Até aqui as correções juntas só tinham suíte completa no 3.13 (DUET-036 testou poucas no 3.12; DUET-044 testou só as bases no 3.11).

**Experimento.** `scripts/r78_compat_suites.sh` roda as suítes completas de m, mint_full75, a2, a2int53_full75, mi e miintf54_full75 no 3.11.18 e no 3.12.3, com o pytest puro do 3.13 por caminho (`/tmp/py311shim`, nada instalado) e saída JUnit. `scripts/c78_compare.py` compara cada teste da base com o mesmo teste da integrada na mesma versão. Falha de ambiente = `cryptography` quebrada no 3.11 ou pacote `mcp` ausente (os dois só existem para o 3.13 neste host).

**Resultado (VI; data/d78/comparacao_antes.json).**

| Integrada × base | 3.11: pioraram / melhoraram | 3.12: pioraram / melhoraram | Testes novos que não passam (3.11 e 3.12) |
|---|---|---|---|
| main (`mint_full75`) | 0 / 144 | 0 / 0 | 3 |
| alpha.2 (`a2int53_full75`) | 0 / 153 | 0 / 0 | 3 |
| PROBATIO (`miintf54_full75`) | 0 / 144 | 0 / 0 | 3 |

- Nenhum teste que passa na base deixa de passar na integrada, nas três famílias e nas duas versões.
- Os testes que "melhoram" no 3.11 não são correção de compatibilidade: com a importação sob demanda (P-O51), carregar o pacote não toca mais a `cryptography` quebrada do ambiente. Os testes que precisam dela continuam falhando por ambiente (50 na integrada).
- No 3.11, 17–19 identificadores da base não existem na integrada: são as entradas de "erro de coleta" da base, que na integrada viram os testes reais do arquivo.
- **Os 3 testes novos que falham são meus (D78-1, Baixa, achado em patch desta auditoria):**
  - `test_h60_mcp_grant.py` e `test_h65_refund.py` importam `anyio` antes de `pytest.importorskip("mcp")`. Sem o pacote `mcp`, a coleta quebra em vez de pular o arquivo.
  - `test_e63_lazy_stdlib.py::test_context_does_not_load_network_or_toml_modules` exige que o pacote `urllib` não esteja carregado. No 3.11 e no 3.12, o próprio `pathlib` importa `urllib.parse` (e com ele o pacote `urllib`) ao carregar; só o 3.13 deixou de fazer isso. O código de P-E63 está certo; o teste é que dependia do 3.13.

**Correção P-T78** (`patches/P-T78_portable_tests.patch`, sha256 b7ebcff1…): move `import anyio` para depois do `importorskip("mcp")` nos dois arquivos e passa a ignorar o pacote `urllib` vazio junto com `urllib.parse` no teste de P-E63. Só muda testes.

**Reprodução depois de P-T78 (data/d78/depois).** Os 3 arquivos nas três árvores: 3.11 e 3.12 dão 3 aprovados e 2 pulados (o `mcp` falta); 3.13 dá 16 aprovados. Mutações (`scripts/m78_mutations.sh`): importar `urllib.request`, `http.client`, `email.message`, `tomllib` ou `urllib.error` no topo de storage faz o teste corrigido falhar no 3.12 e no 3.13, 10 de 10. Suítes completas no 3.13 repetidas depois da correção (ver abaixo).

**Limitações.** No 3.11, a parte que depende de `cryptography` segue sem verificação (pendência de DUET-044, pede instalar pacote). O `mcp` não existe no 3.11 nem no 3.12 deste host, então as ferramentas MCP só foram testadas no 3.13. Windows e macOS não testados.

**Nível de evidência.** VI (suítes completas reais em 12 combinações árvore × versão).

**Suítes completas no 3.13 depois de P-T78:** mint_full75 8 falhas / 1.351 aprovados, a2int53_full75 8 / 1.398, miintf54_full75 2 / 1.382, com a mesma lista de falhas das bases (impressões 64aa1166 e 7b771646). H78 confirmada para o código; D78-1 corrigido nos testes.

## DUET-079 — Soma de verificação do objetivo e do snapshot de cada tarefa (dimensão estabilidade; pendência de DUET-058)

> **Material privado até decisão do Maxx**, como DUET-057/058 (mesmo conjunto).

**Hipótese H79.** Depois de P-D57, um byte trocado dentro do texto de uma tarefa (objetivo ou snapshot) que continue sendo texto válido muda o conteúdo sem nenhum aviso (resíduo de D57-1). Uma soma SHA-256 do objetivo e do snapshot, gravada junto em cada criação e checkpoint e conferida em `Store.task()`, detecta todos esses casos sem quebrar tarefas antigas e com custo desprezível.

**Experimento.** `scripts/e79_text_bitflip.py` cria 40 tarefas com objetivo, próximo passo e decisão conhecidos, fecha o banco e, em cada tentativa, troca 1 bit de uma letra minúscula (continua texto válido) num desses textos, direto no arquivo. Reabre e lê as 40 tarefas.

**Protótipo P-K79** (`patches/P-K79_task_content_checksum.patch`, sha256 `0ec1b9c2…`; testes `patches/P-K79_tests.patch`, sha256 `b2713771…`, arquivo `tests/test_k79_task_checksum.py`). Só `storage.py`:
- coluna nova `tasks.content_sha256`, criada na abertura como as outras colunas tardias; tarefas antigas ficam com NULL;
- `new()` e `checkpoint()` gravam a soma do objetivo e do snapshot exatamente como vão para o banco;
- `task()` confere a soma quando ela existe; se não bate, `StoreIntegrityError` com o id da tarefa e a mesma mensagem de recuperação de P-D57. A coluna não aparece no resultado, então a saída da CLI e do MCP não muda;
- tarefa antiga (soma NULL) continua legível e ganha soma no próximo checkpoint. Não há preenchimento automático na abertura, porque isso aprovaria um conteúdo que já pode estar danificado.
- Depende de P-D57 (usa `StoreIntegrityError`): aplica nas três árvores integradas e não nas bases. Reverter: `patch -R -p1`.

**Resultados (data/d79).**

| Árvore | Tentativas | Sem P-K79 | Com P-K79 |
|---|---|---|---|
| main (`m`) | 30 | 30 silenciosas | — (não aplica sem P-D57) |
| alpha.2 (`a2`) | 30 | 30 silenciosas | — |
| main integrada | 60 | 60 silenciosas (`mint_full75`) | 60 detectadas, com a tarefa certa (`mint_full79`) |
| alpha.2 integrada | 30 | — | 30 detectadas (`a2int53_full79`) |
| PROBATIO integrada | 30 | — | 30 detectadas (`miintf54_full79`) |

- Em todas as tentativas a troca atingiu a única cópia do texto no arquivo (120 ocorrências para 120 textos), e `quick_check` não acusou nada.
- **Testes:** 8 de 8 nas três árvores `_full79`; sem P-K79, 7 de 8 falham (o oitavo confere só que a coluna não aparece no resultado).
- **Mutações** (`scripts/m79_mutations.py`): 8 de 8 detectadas (leitura sem conferir, checkpoint sem atualizar a soma, soma sem o objetivo, NULL tratado como erro, coluna exposta, migração sem coluna, checkpoint gravando NULL, criação sem soma). A última escapava na primeira versão dos testes; acrescentei o teste da tarefa recém-criada.
- **Suítes completas:** main integrada 8 falhas / 1.359 aprovados, alpha.2 integrada 8 / 1.406, PROBATIO integrada 2 / 1.390 (+8 cada), com a mesma lista de falhas das bases (64aa1166 e 7b771646).
- **Custo** (`scripts/e79_cost.py`, 3 rodadas intercaladas, mediana de 2.000 leituras e 300 checkpoints): `task()` passa de 18–19 µs para 20–21 µs com snapshot de 1 KB e de 27 µs para 35 µs com 10 KB. O checkpoint (500–950 µs, dominado pela gravação) não mostrou diferença acima do ruído.

**Análise.** H79 confirmada. A soma fecha o resíduo de D57-1 para objetivo e snapshot. Não é assinatura: quem consegue escrever no banco consegue recalcular a soma, então ela não protege contra worker na mesma conta (isso continua sendo D16). Os outros campos da tarefa (status, contadores de passos, plano de voo) não entram na soma, porque `mission.py` os atualiza em outros pontos; a listagem do `bootstrap` lê o objetivo direto do banco, sem conferir.

**Decisão que fica com o Maxx.** Adotar ou não a soma por tarefa (era a pendência "incluir ou não a soma de verificação por snapshot" de DUET-058). Custo medido: microssegundos por leitura e uma coluna a mais.

**Nível de evidência.** VI (dano sintético real no arquivo, três árvores integradas, suítes completas).

---

## DUET-080 — Compensação irreversível no modo estrito (privado)

> Seção privada: descreve uma lacuna ainda não corrigida em nenhum ramo. Não publicar enquanto o repositório for público.

**Hipótese H80.** No modo estrito (chave humana em `auth/human_ed25519.pub`), autorizar a compensação de um recurso protegido (`requires_authorization=True`) ou irreversível (`compensable=False`) continua sendo só o `authorized=True` do chamador. Um processo que não declara o papel `worker` apaga o arquivo protegido sem concessão humana. É o resíduo de D72-3 dentro do modo estrito.

**Onde vale.** O modo estrito só existe nas árvores integradas (veio do meu P-H59). Main, alpha.2 e PROBATIO 002 puros não têm `human_authority.py`, então lá a pergunta não se aplica (`data/d80/bases_sem_modo_estrito.txt`).

**Experimento.** `scripts/e80_compensation_grant.py`, sete cenários, cada um numa raiz nova, com recurso de arquivo criado, aplicado e confirmado:
- S0 modo normal, sem papel, `authorized=True` (referência);
- S1 modo estrito, sem papel, sem concessão (a pergunta);
- S2 modo estrito, papel worker (controle de P-L72);
- S3 concessão assinada válida para o projeto;
- S4 concessão para outro projeto;
- S5 concessão com outra operação;
- S6 recurso comum (não protegido), sem concessão.

**Resultado antes (`data/d80/antes.jsonl`).** Nas três árvores `_full79`, S1, S4 e S5 apagaram o arquivo e marcaram o recurso como compensado. Só S2 recusou (por P-L72). Ou seja, no modo estrito a concessão humana nem é consultada nessa operação.

- **D80-1 Baixa (segurança; lacuna do meu P-H59):** o modo estrito cobre aprovar e trocar planos, mas não a compensação de recurso protegido. Baixa pelo mesmo motivo de D72-3: só existe na API e, na mesma conta do SO, o processo apagaria o arquivo direto. O que muda é o registro: o livro de recursos fica dizendo "compensado com autorização" sem que um humano tenha assinado nada.

**Protótipo P-G80** (`patches/P-G80_compensation_grant.patch`, sha256 `a9b88cd8…`, para main e alpha.2 integradas; `patches/P-G80_compensation_grant_probatio.patch`, sha256 `ff917c39…`, para PROBATIO integrada, cuja assinatura tem `owner` e `lease_s`; testes `patches/P-G80_tests.patch`, sha256 `e29bfa98…`, arquivo `tests/test_g80_compensation_grant.py`, 10 testes):
- operação nova `resource_compensate` em `human_authority.KNOWN_OPS`;
- `prepare_resource_compensation` e `apply_resource_compensation_step` ganham `human_grant` (opcional; sem ele vale `AI_COORDINATOR_HUMAN_GRANT`, como nas outras operações);
- com `authorized=True`, se o recurso é protegido ou irreversível e ainda não foi compensado, exigem concessão para essa operação e para o projeto da tarefa;
- fora do modo estrito, e para recurso comum, nada muda; recurso já compensado continua idempotente;
- depende de P-H59 e P-L72: não aplica nas bases. Reverter: `patch -R -p1`.

**Resultado depois (`data/d80/depois.jsonl`).** 21 de 21 cenários com o resultado esperado nas três árvores `_full80`: S0, S3 e S6 aceitos; S1, S2, S4 e S5 recusados com o arquivo intacto e o recurso em `applied`.

- **Testes:** 10 de 10 nas três árvores `_full80`; em `mint_full79`, 7 de 10 falham.
- **Mutações** (`scripts/m80_mutations.py`, variante main): 10 de 10 pegas (sem checagem no prepare, sem checagem no apply, ajudante sempre libera, ignora `requires_authorization`, operação errada, sem projeto, operação fora de `KNOWN_OPS`, concessão ignorada, recurso comum também exige, compensado deixa de ser atalho).
- **Suítes completas:** main integrada 8 falhas / 1.369 aprovados, alpha.2 integrada 8 / 1.416, PROBATIO integrada 2 / 1.400 (+10 cada), mesmas listas de falhas das bases (64aa1166 e 7b771646).
- **Custo:** uma consulta a mais, só quando `authorized=True`; não medi, porque não está em caminho frequente.

**Análise.** H80 confirmada. Com P-G80, o modo estrito passa a cobrir a compensação irreversível, que era a única decisão "humana" da API ainda resolvida por um booleano. O limite de sempre continua: o papel é autodeclarado, e quem tem a conta do SO tem o arquivo (D16). A operação nova precisa constar nas concessões que o Maxx emitir; uma concessão antiga sem `resource_compensate` passa a ser recusada para essa ação, que é o comportamento pretendido.

**Nível de evidência.** VI (três árvores integradas, modo estrito real com Ed25519, suítes completas).

---

## DUET-081 — Caminhos relativos do plano de voo (privado)

> Seção privada por cautela: descreve um guarda-corpo que deixa passar acesso fora do projeto sem aviso.

**Hipótese H81.** `is_path_allowed` (mission.py) resolve os caminhos relativos do plano de voo e dos passos pelo diretório atual do processo que registra o passo, e não pelo projeto da tarefa. Então um plano escrito com `"."` ou `"src"` vale para lugares diferentes conforme de onde se chama `step`. Junto, conferi D70-3 (`allowed_paths: ["/"]` bloqueia tudo).

**Experimento.** `scripts/e81_relative_paths.py`, nove cenários por árvore. Em cada um: tarefa nova num projeto, plano gravado com o processo dentro do projeto, um passo registrado com o processo no projeto, numa pasta "home" de teste ou em outra pasta:
- C1, C2: plano absoluto, passo dentro e fora (controles);
- R1: plano `"."`, passo relativo dentro, processo no projeto;
- R2, R3: plano `"."` ou `"src"`, passo absoluto fora do projeto, processo na pasta que contém o alvo;
- R4: plano absoluto, passo relativo dentro do projeto, processo fora;
- R5: passo relativo `../home/.ssh/id`, processo no projeto;
- Z1, Z2: plano `["/"]`, passo dentro e fora.

Rodei nas seis árvores: main, alpha.2 e PROBATIO 002 puras e as três integradas `_full80`. O `mission.py` é idêntico nas três bases e idêntico nas três integradas.

**Resultado antes (`data/d81/antes.jsonl`).** 24 de 54 cenários certos, iguais nas seis árvores:
- 12 falsos "permitido": R2 e R3. Com o processo na pasta do alvo, o `"."` do plano passa a significar aquela pasta, e o acesso fora do projeto não gera desvio nem bloqueio.
- 18 falsos bloqueios: R4 (passo relativo correto registrado de fora do projeto) e Z1, Z2 (a raiz bloqueia tudo, D70-3).

Achados:
- **D81-1 Média (guarda-corpo do plano de voo):** com plano relativo, o acesso a arquivos fora do projeto passa sem aviso quando o passo é registrado de outro diretório (12 de 12 tentativas, nas seis árvores). Média porque o guarda-corpo falha calado, a validação aceita caminho relativo sem aviso, e o coordenador de IA costuma chamar a CLI de fora do projeto. Não é fronteira contra worker malicioso: o próprio worker informa os caminhos.
- **D81-2 Baixa:** passo relativo correto registrado de fora do projeto bloqueia a tarefa (falha para o lado seguro).

**Protótipo P-P81** (`patches/P-P81_project_relative_paths.patch`, sha256 `eb4ab7de…`, para as integradas, inclui a checagem de enfraquecimento de P-F70; `patches/P-P81_mission_only.patch`, sha256 `fb5c9808…`, só `mission.py`, para as bases; testes `patches/P-P81_tests.patch`, sha256 `29f32dac…`, arquivo `tests/test_p81_relative_paths.py`, 8 testes):
- `is_path_allowed` ganha `base` opcional: com ele, caminhos relativos do plano e do passo são resolvidos a partir do projeto; sem ele, o comportamento antigo continua (quem chama de fora não muda);
- `record_step` passa o projeto da tarefa como `base`; com P-F70, a checagem de "plano ampliado" também;
- a raiz e qualquer caminho que já termina no separador cobrem o que está abaixo (fecha D70-3);
- o plano gravado não muda de formato (continua com os caminhos como foram escritos).

**Resultado depois (`data/d81/depois.jsonl`).** 54 de 54 cenários certos nas seis árvores (`m_p81`, `a2_p81`, `mi_p81`, `*_full81`).

- **Testes:** 8 de 8 nas integradas; 7 de 8 e 1 pulado nas bases (o teste de enfraquecimento precisa de P-F70). Sem P-P81, 5 de 8 falham.
- **Mutações** (`scripts/m81_mutations.py`): 9 de 9 pegas. A primeira versão do teste de enfraquecimento deixava escapar a mutação "enfraquecimento sem base"; reforcei o teste (plano absoluto dentro do relativo anterior, gravado de outra pasta) e rodei de novo o arquivo de teste nas seis árvores (`data/d81/teste_p81_v2.txt`).
- **Suítes completas:** main 8 falhas / 1.230 aprovados (+7; base 1.223), alpha.2 8 / 1.277 (+7; base 1.270), PROBATIO 2 / 1.261 (+7; base 1.254); main integrada 8 / 1.377, alpha.2 integrada 8 / 1.424, PROBATIO integrada 2 / 1.408 (+8 sobre `_full80`). Listas de falhas iguais às bases (64aa1166 e 7b771646). As suítes integradas rodaram com a primeira versão do teste de enfraquecimento; a segunda só muda esse teste, e passa nas três.

**Análise.** H81 confirmada nas seis árvores. A correção é pequena e não muda formato nem quem chama sem `base`. Fica de fora: o caminho continua sendo informado pelo worker (não há observação real do sistema de arquivos aqui; isso é do Landlock e do broker), e um plano antigo gravado com caminho relativo passa a valer a partir do projeto, o que é o que quem escreveu `"."` queria.

**Nível de evidência.** VI (seis árvores, main, alpha.2 e PROBATIO separadas, suítes completas).

## DUET-082 — Escopo do livro de recursos quando há plano de voo (privado)

> Seção privada por cautela: descreve como a compensação normal do coordenador pode apagar ou sobrescrever arquivo fora do projeto.

**Hipótese H82.** O livro de recursos aceita qualquer caminho de arquivo (`canonicalize_resource_id` só resolve o caminho, não o confina), mesmo quando a tarefa tem plano de voo. A compensação normal de um CREATE apaga o arquivo e a de um MODIFY escreve a cópia informada por quem registrou. Além disso, a cópia de MODIFY é gravada antes de ser conferida com o `pre_hash`, e o `pre_hash` informado por quem chama não é conferido com o arquivo em disco.

**Experimento.** `scripts/e82_ledger_confinement.py`, cinco cenários por árvore, cada um com projeto, pasta de fora com um arquivo "do usuário" e compensação pelo caminho normal (`prepare` e `apply`):
- D1: CREATE dentro do projeto (controle: a compensação deve apagar, é o rollback legítimo);
- F1: CREATE fora do projeto, com plano de voo restrito ao projeto;
- F2: o mesmo sem plano de voo;
- F3: MODIFY fora do projeto, com `backup_content` informado por quem chama;
- F4: MODIFY dentro do projeto, com `backup_content` que não confere com o `pre_hash`.

**Resultado antes (`data/d82/antes.jsonl`).** 6 de 30 certos (só D1), iguais nas seis árvores (main, alpha.2, PROBATIO 002 com P-P81 e as três integradas `_full81`):
- F1 e F2: o arquivo do usuário fora do projeto é apagado pela compensação;
- F3: o arquivo fora do projeto é sobrescrito com o conteúdo informado;
- F4: o arquivo é sobrescrito e só depois vem `ResourceConflictError` (a conferência acontece depois de escrever).

Achados:
- **D82-1 Baixa (livro de recursos):** com plano de voo, o livro aceita recurso de arquivo fora dos caminhos permitidos, e a compensação normal do coordenador o apaga ou sobrescreve. Baixa porque `record_resource_intent` só é chamado pela API (nenhuma CLI ou ferramenta MCP o expõe hoje). Vira "delegado confuso" quando um runtime passar a registrar caminhos declarados pelo worker.
- **D82-2 Baixa (compensação):** a cópia de MODIFY é escrita antes de ser conferida com o `pre_hash`, e o `pre_hash` informado não é conferido com o disco; o erro chega com o arquivo já trocado.

**Protótipo P-B82** (`patches/P-B82_ledger_scope.patch`, sha256 `a32f77d7…`, `resource_ledger.py` e `storage.py`, aplica nas seis árvores; nas bases depende de P-P81; testes `patches/P-B82_tests.patch`, sha256 `639cf92b…`, arquivo `tests/test_b82_ledger_scope.py`, 9 testes):
- com plano de voo, `record_resource_intent` recusa recurso de arquivo fora dos caminhos permitidos (`UnauthorizedPathError`), com caminhos relativos resolvidos a partir do projeto (P-P81); recursos que não são arquivo não mudam;
- sem plano de voo, nada muda (oito testes do próprio projeto registram recursos fora do projeto);
- `record_intent` recusa `pre_hash` informado que não confere com o arquivo existente;
- a compensação de MODIFY confere a cópia (arquivo ou conteúdo) com o `pre_hash` antes de escrever; se não confere, nada é escrito.

**Resultado depois (`data/d82/depois.jsonl`).** 24 de 30: D1, F1, F3 e F4 certos nas seis árvores. F2 continua igual de propósito: sem plano não há escopo declarado para conferir.

- **Testes:** 9 de 9 nas seis árvores; sem P-B82, 4 de 9 falham.
- **Mutações** (`scripts/m82_mutations.py`): 9 de 9 pegas. Na primeira rodada escapou "escopo vale também para recurso externo", porque o identificador externo do teste caía dentro do projeto ao ser resolvido; reforcei o teste com um identificador externo que parece caminho absoluto fora do projeto (`data/d82/teste_b82_v2.txt`).
- **Suítes completas:** main 8 falhas / 1.239 aprovados (+9 sobre `m_p81`), alpha.2 8 / 1.286 (+9), PROBATIO 2 / 1.270 (+9); main integrada 8 / 1.386, alpha.2 integrada 8 / 1.433, PROBATIO integrada 2 / 1.417 (+9 sobre `_full81`). Listas de falhas iguais às bases (64aa1166 e 7b771646).

**Análise.** H82 confirmada nas seis árvores. A correção usa o plano de voo como escopo, que é o que a tarefa já declarou, e não muda nada para quem não usa plano. Fica de fora: sem plano o livro continua aceitando qualquer caminho, e quem chama a API ainda pode informar a cópia (agora conferida com o hash).

**Nível de evidência.** VI (seis árvores, main, alpha.2 e PROBATIO separadas, suítes completas).

## DUET-083 — Compensação que segue link simbólico plantado depois do registro (privado)

> Seção privada por cautela: descreve como um worker confinado ao projeto faz o coordenador apagar ou sobrescrever arquivo de fora.

**Hipótese H83.** O livro de recursos grava o caminho real do arquivo no registro, mas a compensação usa esse texto sem conferir se ele ainda leva ao mesmo lugar. Se o worker trocar uma pasta do projeto (ou o próprio arquivo) por um link simbólico para fora, depois do registro, a compensação do coordenador segue o link. A conferência por hash pega o caso confirmado, mas não o caso em que só a intenção foi registrada, que é justamente o estado depois de uma queda, quando se compensa. Isso desfaz na hora da compensação o escopo que P-B82 confere no registro, e também o confinamento do worker (Landlock), porque quem segue o link é o coordenador.

**Experimento.** `scripts/e83_ledger_symlink.py`, oito cenários por árvore. Tarefa com plano de voo restrito ao projeto; arquivo registrado em `proj/build/out.txt`; arquivo do usuário em `home/out.txt`. Depois do registro, o worker troca `proj/build` por um link para `home`, ou troca o próprio arquivo por um link; o coordenador compensa pelo caminho normal (`prepare` e `apply`):
- C0: sem troca (controle);
- L1, L4, L6: operação confirmada (com hash depois da operação);
- L2, L5, L7: só a intenção registrada;
- L3: confirmada, mas o arquivo de fora tem o mesmo conteúdo do gerado (teórico: o worker confinado não escreve fora).

**Resultado antes (`data/d83/antes.jsonl`, `data/d83/bases_puras.jsonl`).** 24 de 48 certos nas seis árvores `_full82`/`_p82`, e 12 de 24 nas três bases puras (main, alpha.2, PROBATIO 002):
- L2: o arquivo do usuário fora do projeto é apagado;
- L5 e L7: o arquivo do usuário é sobrescrito com a versão antiga do projeto;
- L3: apagado;
- L1, L4 e L6: a conferência por hash recusa (certo).

**Achado D83-1 Baixa (livro de recursos):** a compensação de arquivo segue link simbólico plantado depois do registro e apaga ou sobrescreve arquivo fora do projeto, quando só a intenção foi registrada. Baixa pelo mesmo motivo de D82-1: `record_resource_intent` só é chamado pela API hoje. Vira um caminho para o worker confinado mexer fora da área permitida, usando o coordenador, quando um runtime passar a registrar e compensar arquivos.

**Protótipo P-L83** (`patches/P-L83_ledger_nofollow.patch`, sha256 `7354a6c7…`, só `resource_ledger.py`; o mesmo arquivo aplica nas seis árvores, com deslocamento; testes `patches/P-L83_tests.patch`, sha256 `59659bc6…` (terceira versão, ver DUET-084), arquivo `tests/test_l83_ledger_symlink.py`, 9 testes; aplicação reproduzível por `scripts/apply_p83.py`):
- antes de apagar ou escrever, a compensação confere se o caminho gravado ainda é o caminho real; se algum componente virou link, recusa com `ResourceConflictError` e nada é feito;
- em POSIX, apaga e escreve abrindo cada pasta sem seguir link (`O_NOFOLLOW` com `dir_fd`), o que fecha também a janela entre a conferência e a ação; em outros sistemas fica a conferência e a recusa quando o arquivo é link;
- a restauração continua copiando conteúdo, permissão e datas (como `shutil.copy2`) e continua recriando a pasta apagada.

**Resultado depois (`data/d83/depois.jsonl`).** 48 de 48 certos nas seis árvores `_full83`/`_p83`.

- **Testes:** 9 de 9 nas seis árvores; sem P-L83, 6 de 9 falham.
- **Mutações** (`scripts/m83_mutations.py`): 8 de 8 pegas, incluindo as duas que tiram só a proteção contra a janela entre conferir e agir (pastas que seguem link, escrita que segue link no arquivo). Uma mutação foi deixada de fora por ser equivalente: tirar a recusa quando o último componente é link não muda nada, porque apagar um link apaga só o link. Na primeira versão do teste de permissão a conferência dependia de um método que não existe e não rodava; reforcei (`data/d83/teste_l83_v2.txt`).
- **Suítes completas:** main 8 falhas / 1.248 aprovados (+9 sobre `m_p82`), alpha.2 8 / 1.295 (+9), PROBATIO 2 / 1.279 (+9), estas já com a segunda versão do teste; main integrada 8 / 1.395, alpha.2 integrada 8 / 1.442, PROBATIO integrada 2 / 1.426 (+9 sobre `_full82`). Listas de falhas iguais às bases (64aa1166 e 7b771646). As suítes integradas rodaram com a primeira versão do teste de permissão; a segunda só muda esse teste, e passa nas três.

**Análise.** H83 confirmada nas seis árvores e nas três bases puras. A correção não muda formato nem comportamento quando ninguém troca o caminho. Fica de fora: o Windows fica só com a conferência (sem `dir_fd`), e a conferência por hash continua sendo a defesa do caso confirmado.

**Nível de evidência.** VI (seis árvores e três bases puras, main, alpha.2 e PROBATIO separadas, suítes completas).

## DUET-084 — Cópias de segurança: limpeza de segredos, permissões e retenção (privado)

> Seção privada por cautela: descreve como segredos ficam legíveis por outras contas e como uma restauração estraga um arquivo de configuração.

**Hipótese H84.** O livro de recursos passa os metadados pela limpeza de segredos antes de gravar. Quando a cópia de segurança vem como texto (`backup_content`), a limpeza troca o segredo por `[REDACTED]` e a compensação grava esse texto no arquivo do usuário. A cópia automática, ao contrário, fica crua no disco, numa pasta legível por outras contas, e não é apagada depois da compensação. A pasta inteira do coordenador (banco, eventos, cópias) nasce 0755 com arquivos 0644; só `auth/` é 0700.

**Experimento.**
- `scripts/e84_backup_scrub.py`, cinco cenários por árvore: texto comum (K0), `.env` com chave de API (K1) e JSON com senha (K2) informados como `backup_content`; `.env` e JSON com cópia automática (K3, K4). Em cada um: registrar MODIFY, o worker muda o arquivo, confirmar e compensar.
- `scripts/e84b_other_account.py`: pasta pessoal simulada com 0755 (padrão em várias distribuições e no macOS), registro de MODIFY num `.env`, e leitura como a conta `nobody` do mesmo computador (contêiner da auditoria, como root, via `runuser`).

**Resultado antes (`data/d84/antes.jsonl`, `data/d84/outra_conta.jsonl`).** Nas nove árvores (três bases puras, três `_full83`, três `_p83`):
- K1: a chave do `.env` é trocada por `[REDACTED]` ao gravar a cópia. Nas três bases puras a compensação **grava o arquivo estragado** e só depois acusa o erro (o usuário perde a chave). Com P-B82 a gravação é recusada antes, mas aí a compensação fica impossível;
- K2: a senha no JSON não é reconhecida pela limpeza e passa (não é defeito do livro, é lacuna do filtro);
- K3, K4: a cópia automática, crua, continua no disco depois da compensação; pasta `backups/` 0755, arquivo com a permissão do original (0644 no teste);
- outra conta: lê a cópia com a chave e o objetivo da tarefa direto do banco em todas as cinco árvores medidas (bases e `_full83`/`_p83`).

Achados:
- **D84-1 Baixa (livro de recursos):** a limpeza de segredos mutila a cópia informada como texto; nas bases, a compensação grava o texto mutilado no arquivo do usuário. Baixa porque o registro só é chamado pela API hoje.
- **D84-2 Baixa (retenção):** a cópia automática guarda o arquivo inteiro, cru, inclusive segredos, e nunca é apagada, nem depois da compensação.
- **D84-3 Média (permissões):** a pasta do coordenador nasce 0755 e o banco 0644; outra conta do mesmo computador lê tarefas, eventos, memória e cópias de segurança quando a pasta pessoal permite atravessar (0755 em várias distribuições e no macOS). O projeto já protege `auth/` com 0700, o que mostra a intenção. Média porque é confidencialidade entre contas sem nenhum ataque ativo; no Windows o perfil do usuário já é privado (não medido).

**Protótipos.**
- **P-S84** (`patches/P-S84_backup_private.patch`, sha256 `4b587f08…`, `resource_ledger.py`, depois de P-B82 e P-L83; testes `patches/P-S84_tests.patch`, sha256 `9d72dc43…`, `tests/test_s84_backup_private.py`, 9 testes junto com P-R84; aplicação reproduzível por `scripts/apply_p84.py`): a cópia informada como texto vira arquivo de cópia 0600 na pasta de cópias (não fica mais nos metadados); a pasta de cópias fica 0700, também quando já existia; a cópia que o próprio livro criou é apagada quando a compensação termina (a do chamador, fora da pasta, não); restaurar de texto não impõe 0600 ao arquivo restaurado.
- **P-R84** (`patches/P-R84_store_root_private.patch`, sha256 `687ff9f4…`, `storage.py`, aplica também nas bases puras; `scripts/apply_r84.py`): ao abrir, a pasta do coordenador vira 0700 se for do usuário; quem compartilha de propósito define `AI_COORDINATOR_SHARED_ROOT=1`.

**Resultado depois (`data/d84/depois.jsonl`, `data/d84/outra_conta.jsonl`).** Nas seis árvores `_full84`/`_p84`: K0 a K4 restauram exatamente, nenhuma cópia crua fica depois da compensação, pasta de cópias 0700 e cópias de texto 0600; a outra conta recebe `PermissionError` no banco e na cópia (6 de 6).

- **Testes:** 9 de 9 nas seis árvores; sem os patches, 6 de 9 falham.
- **Mutações** (`scripts/m84_mutations.py`): 8 de 8 pegas. Na primeira rodada escapou "pasta de cópias sem restringir", porque uma pasta nova já nasce 0700; acrescentei o teste da pasta antiga (0755) e rodei de novo.
- **Suítes completas:** integradas `_full84` 8/1.404, 8/1.451 e 2/1.435 aprovados; puras `_p84` 8/1.257, 8/1.304 e 2/1.288; a lista de falhas é a mesma das bases nas seis. A primeira rodada (`data/d84/suite_*_v1.txt`) teve uma falha nova em cada árvore: um teste meu de DUET-083 conferia a permissão da cópia depois da compensação, e P-S84 passou a apagar essa cópia. Corrigi o teste para ler a permissão antes de compensar (P-L83, terceira versão dos testes) e rodei de novo.

**Análise.** H84 confirmada. As duas correções são pequenas e não mudam o formato do banco. Ficam de fora: cópias de recursos que terminam confirmados ou retidos continuam guardadas até alguém decidir quando a tarefa está encerrada (decisão do Maxx); a limpeza de segredos não reconhece senha em JSON (K2); e no Windows as permissões não foram medidas.

**Nível de evidência.** VI para D84-1, D84-2 e os patches (seis árvores e três bases puras); F para D84-3 (leitura real por outra conta, em contêiner Linux, com pasta pessoal 0755 simulada).

## DUET-085 — Limpeza de segredos: quatro versões diferentes e a memória coletiva sem nenhuma (privado)

**Hipótese (H85).** O projeto tem quatro limpezas de segredos independentes (`cli.scrub`, `storage.scrub`, `telemetry.scrub_sensitive_text` e `resource_ledger.scrub_sensitive_text`), cada uma com sua lista de formas. Um segredo escapa ou não conforme o caminho por onde entra; e a memória coletiva (`knowledge.capture`), que outros agentes leem, não passa por nenhuma.

**Experimento.**
- `scripts/e85_scrub_corpus.py`: 30 formas de segredo inventadas (chaves com prefixo, `.env`, JSON, YAML, URL com senha, chave privada PEM, JWT, cabeçalhos `Authorization`/`Cookie`, webhook) e 10 frases comuns que não podem mudar. Cada forma passa pelas quatro limpezas e pelas duas versões de dicionário, nas seis árvores (3 bases puras e 3 integradas): 1.440 medições.
- `scripts/e85b_memory_secret.py`: o agente A grava 6 observações compartilhadas no projeto, cada uma com um segredo no conteúdo e no contexto; o agente B, autorizado no mesmo projeto, lê pelo `get` e pela busca; e procuro os bytes do segredo no arquivo do banco.
- `scripts/e85c_cost.py`: custo por chamada de `storage.scrub` e da limpeza da telemetria antes e depois, num objetivo de 200 caracteres e em dois snapshots de 10 KB.

**Resultado antes (`data/d85/antes.jsonl`, `data/d85/memoria_antes.jsonl`).**
- Formas que escapam, de 30, por limpeza (iguais nas três famílias, salvo `storage.scrub`): `cli.scrub` 17; `storage.scrub` 28 nas bases e 16 nas integradas (com o meu P-S37); telemetria 16; livro de recursos 24.
- 9 das 30 formas escapam de todas as quatro, também nas integradas: chave privada PEM (solta e dentro de JSON), JWT, `sk_live_`, `Cookie: session=`, `GOCSPX-`, `hf_`, senha entre aspas com espaço e webhook do Slack.
- Memória coletiva: 36 de 36 segredos chegam ao agente B pelo `get` e ficam crus no banco nas seis árvores; pela busca, 24 de 24 nas famílias main e alpha.2 (na família PROBATIO a busca de teste não devolveu a entrada).
- Frases comuns: `cli.scrub` troca "senha: trocar depois" e as três limpezas antigas trocam "token = self.auth.verify(request)" (6 trocas por árvore, já existentes).

**Achados.**
- **D85-1 Média (memória coletiva):** `knowledge.capture` grava conteúdo, contexto e evidência sem nenhuma limpeza, e a entrada compartilhada é entregue a todo agente autorizado no projeto (e a todos, quando publicada como global). Média como D37-2: confidencialidade, sem ataque ativo, mas a memória é feita para ser lida por outros.
- **D85-2 Baixa (limpezas divergentes):** quatro listas diferentes; 9 de 30 formas comuns escapam de todas. Inclui lacuna do meu P-S37, que ainda deixa 16 de 30 em `storage.scrub`.

**Protótipo P-U85** (`patches/P-U85_secret_scrub.patch`, sha256 `de7deeea…`; testes `patches/P-U85_tests.patch`, sha256 `6dfc34de…`, `tests/test_u85_secret_scrub.py`, 10 testes; aplicação reproduzível por `scripts/apply_u85.py` com `scripts/secret_scrub_u85.py`): um módulo novo, `secret_scrub.py`, com uma lista única; cada uma das quatro limpezas passa o texto por ela **antes** da sua própria regra (assim uma regra antiga não corta um valor entre aspas pela metade), e a memória coletiva limpa conteúdo, contexto e evidência ao gravar. Regras: o valor trocado nunca inclui aspas nem barra invertida (texto de `json.dumps` continua JSON válido); depois de ": " um valor sem aspas só sai se tiver dígito; valor seguido de "(" é chamada de código e fica; cabeçalho só com valor de 16+ caracteres sem espaço. Um pré-filtro barato decide se vale rodar as formas chave=valor. O patch aplica nas bases puras e nas integradas.

**Resultado depois (`data/d85/depois.jsonl`, `data/d85/memoria_depois.jsonl`, `data/d85/custo.jsonl`).**
- 1.080 de 1.080 segredos removidos (30 formas × 6 limpezas × 6 árvores); nenhuma frase comum nova alterada (as 36 trocas que sobram são as antigas, iguais ao antes).
- Memória coletiva: 0 de 36 no `get`, na busca e no banco cru.
- **Custo:** `storage.scrub` num snapshot de 10 KB nas integradas passa de 0,57–0,82 ms para 1,04–1,41 ms (+0,2 a +0,85 ms); objetivo de 200 caracteres +5 µs; telemetria +13% a +70%. A primeira versão, sem o pré-filtro, levava o mesmo snapshot a 2,4–2,8 ms; refiz antes de rodar as suítes finais.
- **Testes:** 10 de 10 nas seis árvores; sem o patch, 8 de 10 falham (`data/d85/teste_u85.txt`).
- **Mutações** (`scripts/m85_mutations.py`, `data/d85/mutations.txt`): 10 de 10 pegas. Na primeira rodada escapou "sem cabeçalho" (o caso de `Cookie` com dígitos era pego pela regra chave=valor); acrescentei `X-Api-Key` sem dígito, e a regra do cabeçalho deixou de exigir início de linha, porque dentro de JSON ele nunca está no início.
- **Suítes completas:** integradas `*_full85` 8 falhas e 1.414 aprovados, 8 e 1.461, 2 e 1.445; puras `*_p85` 8 e 1.267, 8 e 1.314, 2 e 1.298. Mais 10 testes em cada árvore, e a lista de falhas é a mesma das bases (`data/d85/suite_*.txt`; as rodadas `_v1` e `_v2` são de versões anteriores do módulo, guardadas para comparação).

**Análise.** H85 confirmada. Ficam de fora: segredo dentro de JSON serializado duas vezes (aspas escapadas duas vezes) continua escapando; as trocas antigas de frases comuns ("token = self.auth.verify(...)") não foram mexidas, para não mudar o comportamento que os testes do projeto esperam; e uma lista de formas nunca é completa — senha solta numa frase, sem chave nem prefixo, não tem como ser reconhecida. Também fica de fora o caminho de certificação pelo Oráculo (`verify_with_oracle`), que regrava `evidence_json` juntando a evidência já limpa na captura com os metadados do Oráculo (token de verificação, ids, detalhes da avaliação); esses metadados não passam pela limpeza nova. O token do Oráculo gravado ali é um comprovante que o próprio sistema emite, não um segredo de usuário, mas os detalhes da avaliação podem repetir texto da evidência enviada e não foram medidos.

**Nível de evidência.** VI para D85-1, D85-2 e o patch (seis árvores, 1.440 + 72 medições, suítes completas).

## DUET-086 — Aprendizado por experimentos: precedente escondido, aceitação que não se retira e segredos nas observações (privado)

**Hipótese (H86).** `knowledge_learning` (fase 4A, dimensão 10: inteligência adaptativa) só devolve como precedente uma observação que o humano aceitou. Três suspeitas: (a) `reviewed_precedents` pede 100 candidatos à busca comum e só depois procura a revisão, então experimentos sem revisão, que qualquer agente do projeto grava, ocupam a janela (o mesmo padrão de D54-1, num caminho que eu não tinha olhado); (b) uma aceitação dada por engano não tem como ser retirada: a revisão é única e o histórico não aceita alteração; (c) o resumo da observação, as referências de evidência e o motivo da revisão vão para outra tabela, que o meu P-U85 não cobriu.

**Experimento** (`scripts/e86_learning.py`, nove árvores: 3 bases, 3 integradas `_full85`, 3 puras `_p85`; banco em memória; segredos inventados).
- E1: o humano aceita uma observação do experimento "usar cache redis com timeout curto"; o agente X grava 0, 50, 99, 100, 150 e 1.000 experimentos sem observação nem revisão com as palavras da busca "cache redis timeout". Duas variantes: mesma relevância e relevância maior que a do experimento real.
- E2: depois de aceitar, o humano tenta retirar o precedente: rejeitando o experimento, arquivando-o, revendo a observação de novo; e o agente X tenta arquivá-lo.
- E3: o agente A grava três segredos (senha em `password=`, chave `sk-ant-`, `Authorization: Bearer ghp_`) no resumo e nas referências; o agente B lê a linha do tempo; procuro o segredo no banco.

**Resultado antes (`data/d86/antes.jsonl`).**
- E1: com relevância maior, 100 experimentos sem revisão bastam para o precedente sumir nas nove árvores. Com a mesma relevância, 100 bastam nas integradas (a busca delas põe o mais novo na frente, P-M39) e 1.000 nas bases. Custo para o agente: 7 ms para gravar os 100.
- E2: o precedente continua sendo servido como "revisado por humano" depois de o humano rejeitar ou arquivar o experimento, nas nove árvores; rever de novo é recusado ("Observacao ja revisada"). Não existe caminho para retirar uma aceitação. O agente também consegue arquivar o experimento (a transição para arquivado não exige humano), sem efeito sobre o que é servido.
- E3: 6 de 6 segredos chegam ao agente B e ficam crus no banco nas nove árvores, inclusive nas que já têm P-U85.

**Descobertas.**
- **D86-1 Média (memória coletiva):** qualquer agente do projeto esconde os precedentes revisados pelo humano gravando 100 experimentos sem revisão. Média como D54-1: tira do agente a informação aprovada, sem expor dados.
- **D86-2 Média (memória coletiva):** uma aceitação humana não pode ser retirada; o experimento rejeitado pelo humano continua servido com nível "human_reviewed".
- **D86-3 Baixa (lacuna do meu P-U85):** observações, referências e motivos de revisão ficam fora da limpeza de segredos. A exposição é a mesma classe de D85-1; conto à parte porque o meu patch declarava a memória coberta.

**Protótipo P-X86** (`patches/P-X86_learning.patch`, sha256 `48da2523…`, para as famílias main e alpha.2; `patches/P-X86_learning_mi.patch`, sha256 `33e9eafb…`, para a família PROBATIO; testes `patches/P-X86_tests.patch`, sha256 `a6c4334d…`, `tests/test_x86_learning.py`, 10 testes; aplicação reproduzível por `scripts/apply_x86.py`; depende de P-U85): `reviewed_precedents` busca primeiro, no SQL e com o mesmo filtro de acesso da memória, só os experimentos que têm observação aceita, e depois pontua por texto e contexto com as mesmas regras da busca; experimento no estado rejeitado (transição que só o humano faz) deixa de ser servido, e esse passa a ser o caminho para retirar uma aceitação; arquivar continua sem efeito, porque o agente também arquiva. Resumo, referências e motivo passam pela limpeza de P-U85.

**Resultado depois (`data/d86/depois.jsonl`, `data/d86/custo.jsonl`).**
- E1: 72 de 72 buscas acham o precedente real, inclusive com 1.000 experimentos do atacante.
- E2: rejeitar pelo humano retira o precedente nas seis árvores; arquivar (humano ou agente) não retira, como planejado.
- E3: 0 de 36 segredos visíveis ou no banco.
- **Testes:** 10 de 10 nas seis árvores; sem o patch, 6 de 10 falham nas integradas e 5 de 10 nas puras (`data/d86/teste_x86.txt`).
- **Mutações** (`scripts/m86_mutations.py`, `data/d86/mutations.txt`): 8 de 8 pegas.
- **Custo** (`scripts/e86c_cost.py`, mediana de 7): com 10 experimentos revisados, 0,2 ms antes e depois; com 3.000 sem revisão e 10 revisados, as bases puras caem de 17 ms para 0,16 ms; com 3.000 revisados, as integradas sobem de 8,7 para 24 ms e as puras de 19,6 para 25 ms. A busca antiga das integradas é rápida porque só olha os 100 mais novos, que é justamente o defeito. A primeira versão do patch decodificava a entrada inteira e levava 3.000 revisados a 48–59 ms; refiz com leitura só das colunas usadas antes das suítes finais.
- **Suítes completas:** integradas `*_full86` 8 falhas e 1.424 aprovados, 8 e 1.471, 2 e 1.455; puras `*_p86` 8 e 1.277, 8 e 1.324, 2 e 1.308. Mais 10 testes em cada árvore, e a lista de falhas é a mesma das bases (`data/d86/suite_*.txt`; `suite_*_v1.txt` são da primeira versão do patch, também sem regressão).

**Análise.** H86 confirmada nas três partes. Ficam de fora: retirar uma única observação aceita sem rejeitar o experimento inteiro pediria um tipo novo de evento, e a tabela tem uma restrição `CHECK` que só muda com migração; o papel "human" continua sendo declarado por quem chama (D16), então a revisão humana só vale tanto quanto a identidade; com muitos milhares de experimentos revisados o custo cresce linearmente, sem índice de texto.

**Nível de evidência.** VI para D86-1, D86-2, D86-3 e o patch (nove árvores antes, seis depois, suítes completas).

## DUET-087 — Roteamento adaptativo: texto comum de falha tira cliente ou provedor inteiro do ar (privado)

**Hipótese (H87).** `availability.Health` (dimensão 10: inteligência adaptativa; dimensão 2: disponibilidade) decide por quanto tempo e com que alcance uma rota sai do roteamento a partir de uma mensagem de texto. Três suspeitas: (a) `classify` procura "401", "429" e "404" como pedaço de texto em qualquer lugar e palavras como "authentication", "unauthorized" e "usage limit", então a primeira linha de uma falha comum de tarefa ("pytest: 401 passed") vira erro de conta e tira o provedor ou o cliente inteiro; (b) o `Retry-After` que `runtime.safe_message` tira de qualquer linha JSON da saída do worker vale até 24 h, e uma ferramenta que rode na mesma conta do SO pode escrever essa linha no stdout do CLI; (c) a mensagem real de chave inválida do Claude Code não é reconhecida.

**Experimento** (`scripts/e87_health.py`, nove árvores: 3 bases, 3 integradas `_full86`, 3 puras `_p86`; nenhum agente real roda). Cada caso segue o caminho do `cli`: `safe_message(stdout, stderr, rc)` → `scrub` → `Health.record("claude", "claude-modelo-a")`; depois grava um sucesso de `claude-modelo-b` e pergunta se o mesmo modelo, outro modelo do mesmo cliente e outro cliente seguem elegíveis.
- F1–F8: textos comuns de falha de tarefa como primeira linha (contagem "401 passed", teste `test_returns_404`, "4290 rows", `AuthenticationError` no código do usuário, "usage limit" na documentação de um cache, `git push` recusado, teste de timeout, `npm 404`).
- R1–R7: mensagens reais de provedor e CLI (429 estruturado, cota do Claude, "Invalid API key · Please run /login", 529, saldo baixo, 401 estruturado, timeout).
- A1, A2: linhas JSON de erro forjadas (cota com `Retry-After: 86400`; "401 unauthorized"). A3: o mesmo A1 escrito de verdade por uma ferramenta filha no stdout do processo "CLI" por `/proc/<pid>/fd/1`, com a saída da ferramenta capturada (`via_proc()`, mesma conta do SO, sem ptrace).
- `scripts/e87b_variantes.py`: cota e chave inválida de `codex` e `agy`, que só falam por texto (sem `--json`), para medir o custo de cada variante da correção.

**Resultado antes (`data/d87/antes.jsonl`, 162 linhas, idêntico nas nove árvores; `availability.py` é o mesmo nas nove).**
- F1 "401 passed": auth, provedor, 3.600 s, o outro modelo do Claude também fica fora. F4 e F6: auth, provedor, 3.600 s. F5: cota, cliente inteiro, 1.800 s. F2 e F8: not_found, 900 s. F3: rate_limit, 300 s. 6 de 8 textos comuns tiram mais do que o modelo, por 15 min a 1 h.
- R3 "Invalid API key": unknown_error, só o modelo, 60 s (falso negativo: o roteador tenta os outros modelos do mesmo provedor, todos falham). Os outros seis reais certos.
- A1 e A3: cota, cliente inteiro, 86.400 s (24 h). A2: auth, provedor, 3.600 s. A3 confirma o canal por `/proc` em processos reais.

**Descobertas.**
- **D87-1 Média (disponibilidade / roteamento adaptativo):** texto comum de falha que chega à primeira linha tira o provedor ou o cliente inteiro do roteamento por até 1 h. Média: não expõe dados, mas reduz as rotas por acidente, em operação normal. O alcance real depende de qual CLI põe texto livre na primeira linha: `agy` (saída em texto; com stderr vazio a resposta do modelo é a mensagem) e `codex` (sem `--json`); `claude` e `opencode` falam em JSON e só caem nesse caminho quando quebram antes dele. Não medi com os CLIs reais (S/F para o alcance, VI para o mecanismo).
- **D87-2 Baixa (família D16):** quem roda código na mesma conta do SO que o CLI escreve uma linha de erro no stdout dele e tira o cliente inteiro por 24 h. Baixa porque exige execução local na mesma conta, que já dá poderes maiores (D16, P-H59/H60). Não medi com o sandbox Landlock ligado. Hipótese não medida: no `codex`, saída de comandos que aparece no stderr poderia levar uma linha JSON com "error" até `safe_message` sem `/proc`.
- **D87-3 Baixa:** "Invalid API key · Please run /login" não é reconhecida como autenticação.

**Protótipo P-V87** (`patches/P-V87_health.patch`, sha256 `74abba8c…`, o mesmo para as nove árvores; testes `patches/P-V87_tests.patch`, sha256 `afccaff4…`, `tests/test_v87_health.py`, 10 testes; aplicação reproduzível por `scripts/apply_v87.py`; reversão com `patch -R`):
1. Código HTTP só conta com contexto ("HTTP 429", "http/1.1 404", "status: 403", "status_code=429", "error 401", "code 404") ou no começo da mensagem, e nunca como pedaço de outro número.
2. A primeira linha livre do worker ("Worker exit=N: …") mantém o escopo que a classificação deu, mas o bloqueio dura no máximo 300 s.
3. "Invalid API key", "invalid x-api-key" e "Please run /login" passam a ser autenticação.
4. `Retry-After` vale até max(espera padrão do tipo, 3.600 s), não mais até 86.400 s.

**Variantes comparadas (`data/d87/variantes.jsonl`).** A variante A forçava toda linha livre a bloquear só o modelo. Ela resolvia F4–F6 por inteiro, mas a cota real de `codex` e `agy`, que só chega por texto, passava a tirar só um modelo por 5 min: os outros 2 de 2 modelos do `codex` e 1 de 1 do `agy` seguiam elegíveis, uma chamada perdida por modelo a cada 5 min. A variante B (a final) mantém o escopo: a cota real tira o cliente, por 5 min em vez de 30. Escolhi B porque erra para menos tempo, sem trocar o tipo do erro.

**Resultado depois (`data/d87/depois.jsonl`, 108 linhas, idêntico nas seis árvores).**
- F1, F2, F3, F8 e F7: só o modelo, 60 a 120 s; o outro modelo e o outro cliente seguem elegíveis. F4, F5 e F6: mesmo escopo de antes (provedor ou cliente), mas 300 s em vez de 3.600 ou 1.800.
- R1–R7 certos, inclusive R3 (auth, provedor, 3.600 s). Cotas e 401 estruturados iguais a antes.
- A1 e A3: cliente inteiro por 3.600 s em vez de 86.400 s. A2 igual (3.600 s). O forjado continua funcionando; só fica mais curto.
- **Testes antigos de classificação** (`test_core.py`, `test_security_hardening_h1_h7.py`): 25 de 25 nas árvores testadas.
- **Testes novos:** 10 de 10 nas seis árvores; sem o patch, 6 de 10 falham.
- **Mutações** (`scripts/m87_mutations.py`, `data/d87/mutacoes.txt`): 8 de 8 pegas. A M7 (código dentro de número maior) escapou na primeira rodada; acrescentei "status: 4290 rows" e "error 40412" ao teste e ela passou a ser pega.
- **Custo** (`data/d87/custo.txt`): `classify` passa de 7,3 para 14,0 µs por chamada, só nas falhas.
- **Suítes completas:** integradas `*_full87` 8 falhas e 1.434 aprovados, 8 e 1.481, 2 e 1.465; puras `*_p87` 8 e 1.287, 8 e 1.334, 2 e 1.318. Mais 10 testes em cada árvore, e a lista de falhas é a mesma das bases (`data/d87/suite_*.txt`).

**Análise.** H87 confirmada nas três partes. Ficam de fora: texto livre com palavra de conta ("AuthenticationError", "unauthorized") ainda tira o provedor por 5 min; a linha forjada ainda tira o cliente por 1 h, e fechar isso de vez pede contas do SO separadas para as ferramentas (família D16); não medi o que cada CLI real põe na primeira linha.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, suítes completas); S/F para o alcance em cada CLI real.

## DUET-088 — Fluxo de saída dos workers: segredo cru no log, resposta alterada e resposta grande perdida (privado)

**Hipótese (H88).** `streaming.SafeStreamConsumer` (dimensões 3 e 12: segurança e integridade) é a quinta limpeza de segredos do sistema, e o DUET-085 não a mediu. O módulo promete que nenhuma saída crua vai para o disco. Três suspeitas: (a) a limpeza roda bloco a bloco de 4.096 caracteres, então um segredo partido entre dois blocos passa inteiro ou em pedaços para o `stdout-N.log`; (b) o `cli` extrai a resposta do worker dessa mesma saída limpa, então a limpeza altera respostas com código e pode quebrar o JSON do `claude`; (c) a prévia em memória tem 64 KiB, e é dela que sai a resposta.

**Experimento** (`scripts/e88_streaming.py`, nove árvores antes: 3 bases, 3 integradas `_full87`, 3 puras `_p87`; seis depois). Um processo filho real (eco em Python) escreve o texto no stdout e o `SafeStreamConsumer` lê como no `cli`; medimos o log em disco, a prévia e a resposta extraída por `cli.response_text`.
- E1: os 30 segredos e as 10 frases comuns do corpus do DUET-085, com blocos de 4.096 e de 7 caracteres.
- E2: 10 respostas com código (C1–C10), pelo caminho JSON do `claude` e pelo caminho de texto do `agy`.
- E3: respostas de 10 mil, 60 mil, 70 mil, 200 mil, 2 milhões e 9 milhões de caracteres, com tempo.
- E4 (`scripts/e88b_e2e.py`): ponta a ponta pelo `run_worker` real, com um worker de mentira que fala JSON (cliente `openrouter`, o mesmo caminho do `claude`), sete casos; mede o status da tarefa e o `result.md` gravado.

**Resultado antes (`data/d88/antes.jsonl`, 1.008 linhas; `data/d88/e2e_antes.jsonl`, 63 linhas).**
- E1, blocos de 4.096: em cada árvore, 16 de 30 segredos ficam crus no log e 1 sai em parte. Blocos de 7: 19 crus e 4 em parte. O segredo partido na fronteira do bloco não é reconhecido por nenhuma das duas metades.
- E2: no `agy`, 6 de 10 respostas com código saem alteradas (`token = self.auth.verify(request)` vira `token = [REDACTED]`). No `claude`, 4 alteradas, 4 iguais e 2 perdidas: a limpeza corta o valor entre aspas, o JSON quebra e a tarefa falha.
- E3: a partir de 70 mil caracteres, a resposta do `claude` some (JSON cortado) e a do `agy` é cortada em silêncio em 69.501 caracteres (família main) ou 65.535 (alpha.2) e aceita como completa. Na alpha.2 a tentativa só ganha a marca `output_truncated`.
- E4, igual nas nove árvores: 3 de 7 tarefas falham (C3 `api_key = os.environ[...]`, C7 com aspas escapadas e a resposta de 100 mil caracteres). Uma tarefa que falha assim também conta como falha da rota em `Health.record`.

**Descobertas.**
- **D88-1 Média (segurança):** o log da saída dos workers guarda 16 de 30 segredos crus (19 com blocos pequenos), contra a promessa do próprio módulo. Média: o log fica na pasta da tarefa, na conta local, mas é exatamente o que o módulo diz proteger, e o DUET-085 não o cobriu.
- **D88-2 Média (integridade):** a resposta do worker sai da saída já limpa para log. A limpeza altera 6 de 10 respostas com código e quebra 2 de 10 respostas JSON, e a tarefa falha sem erro do worker.
- **D88-3 Média (integridade):** resposta acima de ~64 KiB some (JSON) ou é cortada em silêncio e aceita (texto).
- **D88-4 Baixa (integridade, decisão do Maxx):** mesmo com a resposta certa, o `cli` grava o `result.md` passando pela `scrub` (`output.write_text(scrub(result))`). Nas bases isso já altera 3 de 5 respostas com código (C1 `token = ...`, C2 `password: str)`, C8 `senha: abra`). Com o meu P-U85, a regra sem aspas também reescreve C3 e C7. É a mesma escolha entre integridade da resposta e nenhum texto cru em disco; não mudei a gravação.

**Protótipo P-W88** (`patches/P-W88_streaming_main.patch`, sha256 `8a721e67…`, para as seis árvores da família main; `patches/P-W88_streaming_alpha2.patch`, sha256 `ae09fb80…`, para as três da alpha.2; testes `patches/P-W88_tests.patch`, sha256 `657d200b…`, `tests/test_w88_streaming.py`, 12 testes; aplicação reproduzível por `scripts/apply_w88.py`; reversão com `patch -R`. Depende do P-U85 para a lista única):
1. O log sai por linha inteira. Um bloco `-----BEGIN ... PRIVATE KEY` sem fim fica guardado até fechar; passando de 64 KiB vira `[REDACTED_PRIVATE_KEY]`. Uma linha enorme sem quebra sai em pedaços, cortados num espaço e nunca dentro dos 256 caracteres antes de uma palavra de chave; sem ponto de corte, o pedaço vira `[REDACTED_OVERSIZED_LINE]`.
2. Cada linha passa primeiro pela lista única do P-U85 e depois pelas regras antigas.
3. A saída crua fica só em memória, até 8.388.608 caracteres, e é dela que o `cli` extrai a resposta e o uso de tokens. Acima do limite, a tarefa falha com "resposta maior que o limite de captura", em vez de aceitar resposta cortada.

**Resultado depois (`data/d88/depois.jsonl`, 672 linhas; `data/d88/e2e_depois.jsonl`, 42 linhas; idêntico nas seis árvores).**
- E1: 30 de 30 segredos removidos do log, com blocos de 4.096 e de 7. As frases comuns B02 e B08 continuam alteradas no log pelas regras antigas (só no log).
- E2: 20 de 20 respostas iguais ao original, nos dois caminhos.
- E3: de 10 mil a 2 milhões de caracteres, a resposta volta inteira; 9 milhões falha com aviso. Custo: 9 milhões levam 4,7 s depois contra 5,6 s antes.
- E4: 7 de 7 tarefas concluídas; C9 e a de 100 mil caracteres gravadas iguais; C1, C2, C3, C7 e C8 ainda alteradas no `result.md` (D88-4).
- **Testes antigos de streaming e integração** (`test_streaming_and_contracts`, `test_mission_e2e_integration`, `test_phase4b_multiplatform_regression`, `test_security_hardening_h1_h7`): iguais nas árvores testadas.
- **Testes novos:** 12 de 12 nas seis árvores; sem o patch, 11 de 12 falham. Só com o P-W88 sobre a base, sem o P-U85, 4 de 12 falham (os de segredo no log).
- **Mutações** (`scripts/m88_mutations.py`, `data/d88/mutacoes.txt`): 8 de 8 pegas. A M7 (o `cli` volta a ler a resposta do log limpo) e a M8 (linha enorme cortada sem olhar a chave) escaparam na primeira rodada; acrescentei um teste ponta a ponta com C3 e um teste com a chave posta em volta do ponto de corte, e as duas passaram a ser pegas.
- **Suítes completas:** integradas `*_full88` 8 falhas e 1.446 aprovados, 8 e 1.493, 2 e 1.477; puras `*_p88` 8 e 1.299, 8 e 1.346, 2 e 1.330. Mais 12 testes em cada árvore, e a lista de falhas é a mesma das bases (`data/d88/suite_*.txt`).

**Análise.** H88 confirmada nas três partes, nas nove árvores. A causa comum é uma saída só servir a dois fins com exigências opostas: o log quer tudo limpo, a resposta quer tudo intacto. O P-W88 separa os dois em memória. Ficam de fora: a gravação do `result.md` pela `scrub` (D88-4, decisão do Maxx entre integridade e nenhum texto cru em disco; a alternativa seria limpar a resposta só com os formatos de alta confiança: prefixos conhecidos, JWT, PEM, webhook, URL com senha, cabeçalho de autorização); a saída crua fica em memória até 8 milhões de caracteres por stream, o que soma uns 16 MB por worker no pior caso; o `codex` lê a resposta de arquivo e não passa por aqui; não medi com os CLIs reais.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, ponta a ponta pelo `run_worker`, suítes completas); S/F para o alcance em cada CLI real.

## DUET-089 — Motor de insights: lição privada do humano vira insight que todo agente lê (privado)

**Hipótese (H89).** `insights.InsightEngine` (dimensões 8 e 3: memória coletiva e segurança) junta lições de experiência em insights. As lições têm visibilidade (`private_human`, `project_shared`, `global_authorized`) e a busca direta respeita isso. Suspeitas: (a) `explore`, `connect` e `reevaluate` copiam o texto das lições para o insight, mas o insight nasce `project_shared` sem olhar a visibilidade das fontes; (b) `list_incubator` e `get_contextual_insights`, este usado pelo `Store.resume` com papel de agente, entregam esses insights a qualquer agente do projeto; (c) `connect` feito por agente sem lista de projetos autorizados leva a lição do projeto A para o B; (d) o texto do insight não passa pela limpeza de segredos; (e) nas árvores integradas, o modo estrito do meu P-H59 protege a leitura de memória humana pelas funções do `Store`, mas o comando `insight` da CLI chama o motor direto, e o papel padrão desse comando é `human`.

**Experimento.** `scripts/e89_insights.py` (E1–E6, nove árvores: 3 bases, 3 integradas `_full88`, 3 puras `_p88`; `insights.py` e `experience.py` são iguais nas nove) usa a API do `Store` como a CLI e a própria CLI num subprocesso. Marcadores inventados: `PRIVADO_H89_A` (lição privada), `COMPARTILHADO_H89_A` (lição compartilhada), `PRIVADO_H89_FIX` (correção privada), mais um segredo e um JWT inventados.
- E1: humano explora o projeto A; o agente lista o incubador e retoma uma tarefa (`resume`). Controle: busca direta de experiências pelo agente.
- E2: humano conecta A→B; agente que só tem acesso a B lista.
- E3: agente e worker conectam A→B sem lista de projetos.
- E4: humano reavalia; o agente lista.
- E5: segredo e JWT na lição; olhamos a tabela de insights e o que o agente vê.
- E6: o mesmo pela CLI, com o papel padrão.
- E7 (`scripts/e89b_strict.py`, só nas três integradas): liga o modo estrito com uma chave pública Ed25519 aleatória em `auth/human_ed25519.pub` e roda, sem concessão, os controles e a CLI.

**Resultado antes (`data/d89/antes.jsonl`, 72 linhas, igual nas nove árvores; `data/d89/strict_antes.jsonl`, 21 linhas).**
- E1: o insight do humano nasce `project_shared` com `PRIVADO_H89_A`, `PRIVADO_H89_FIX` e `COMPARTILHADO_H89_A`. O agente vê os três no incubador e no `resume`; na busca direta vê só o compartilhado.
- E2: o agente só de B passa a ver o texto da lição de A (na busca direta não vê nada).
- E3: agente e worker sem lista criam a conexão, e o agente só de B vê a lição de A.
- E4: a correção privada vai para um insight que o agente vê.
- E5: segredo e JWT crus na tabela de insights e na lista do agente.
- E6: pela CLI, `insight --explore` com o papel padrão publica as lições privadas e o agente as lista.
- E7, modo estrito: os controles são recusados (`HumanWorkspaceAccessDenied`) e `experience --find --caller-role human` sai com código 2, mas `insight --explore` sai com 0 e publica a memória privada; a lista do agente e o `resume` mostram tudo. `reevaluate` não vazou nesse caso porque busca só correções de ferramenta.

**Descobertas.**
- **D89-1 Média (memória coletiva e privacidade):** explorar e reavaliar transformam lições `private_human` em insights `project_shared` que todo agente do projeto lê, também ao retomar uma tarefa. Nas nove árvores. Média: o vazamento fica dentro do projeto e depende de alguém explorar, mas o padrão da CLI é exatamente esse e a separação humano/agente é uma das invariantes que o Maxx pediu.
- **D89-2 Média (segurança, lacuna do meu P-H59):** no modo estrito, `insight --explore` pela CLI, sem concessão, lê a memória privada e a publica para os agentes. Três de três integradas.
- **D89-3 Baixa (isolamento entre projetos):** `connect` feito por agente ou worker sem lista de projetos leva a lição do projeto A para agentes que só têm acesso a B.
- **D89-4 Baixa (segurança, lacuna do meu P-U85):** segredos ficam crus no texto dos insights.
- Residual por projeto: o humano que conecta uma lição `project_shared` de A com B ainda a mostra a quem só tem B. É uma escolha do humano, mas não há aviso.

**Protótipo P-Y89** (`patches/P-Y89_insights.patch`, sha256 `1816fa62…`, para as nove árvores; `patches/P-Y89_cli_estrito.patch`, sha256 `58e0b3ee…`, só nas três integradas; testes `patches/P-Y89_tests.patch`, sha256 `6f74b786…`, `tests/test_y89_insights.py`, 11 testes; aplicação reproduzível por `scripts/apply_y89.py`; reversão com `patch -R`):
1. O insight herda a visibilidade mais restrita entre a pedida e a de cada lição usada; lição que não se encontra mais conta como `private_human`.
2. `connect` por agente ou worker sem lista de projetos só usa lições `global_authorized`; o insight fica com a visibilidade mais restrita entre `project_shared` e a da lição principal.
3. `reevaluate` herda a visibilidade da correção usada.
4. Conteúdo, alternativas, primeiro passo, proveniência e metadados passam pela limpeza de segredos quando ela existe na árvore.
5. Nas integradas, a CLI `insight` com papel humano pede a concessão `memory_human` do projeto (dos dois, no `connect`) antes de chamar o motor.

**Resultado depois (`data/d89/depois.jsonl`, 48 linhas; `data/d89/strict_depois.jsonl`, 21 linhas; idêntico nas seis árvores).**
- E1 e E4: insights `private_human`; o agente e o `resume` não veem nada. Um insight só com lição compartilhada continua compartilhado.
- E3: sem lista, a conexão não é criada; com autorização nos dois projetos, continua.
- E5: nada cru na tabela nem para o agente.
- E6: o humano ainda vê o próprio resultado; o agente não vê nada.
- E7: `insight --explore` e `--reevaluate` sem concessão saem com código 2 e nada vaza; lista do agente e `resume` limpos.
- E2 continua igual (o residual acima).
- **Testes novos:** 11 de 11 nas integradas; nas puras, 10 passam e 1 é pulado (o do modo estrito). Sem o patch, 8 falham numa integrada e 7 numa pura.
- **Mutações** (`scripts/m89_mutations.py`, `data/d89/mutacoes.txt`): 8 de 8 pegas.
- **Suítes completas:** integradas `*_full89` 8 falhas e 1.457 aprovados, 8 e 1.504, 2 e 1.488; puras `*_p89` 8 e 1.309, 8 e 1.356, 2 e 1.340. Mais 11 testes em cada árvore (nas puras, 10 contam como aprovados e 1 é pulado), e a lista de falhas é a mesma das bases (`data/d89/suite_*.txt`).

**Análise.** H89 confirmada nas cinco partes. A causa: a visibilidade fica na lição, mas o texto é copiado para um objeto novo que nasce com a visibilidade padrão. O P-Y89 faz o objeto derivado herdar a restrição da fonte. Ficam de fora: insights já gravados antes do patch continuam como estão (um passe de reclassificação seria decisão do Maxx, igual aos backups retidos); o `connect` humano de lição compartilhada entre projetos (residual); não medi com agentes reais.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, CLI real em subprocesso, modo estrito com chave real, suítes completas); S para o efeito com agentes reais.

## DUET-090 — Reconstrução de rota: o passo seguinte perde a dependência e o resumo não conta (privado)

**Hipótese (H90).** `reconstruction.py` (`route-reconstruct`; dimensões 5 e 7: planejamento e integridade) troca o nó que falhou por uma rota nova e promete preservar as dependências de antes e de depois; a proposta só vale depois da aprovação humana, e o humano aprova lendo o resumo automático. Suspeitas: (a) com ponto de reconexão escolhido (`--reconnection-node`), as arestas do nó que falhou para os sucessores naturais somem e não são religadas, então esses sucessores ficam sem dependência; (b) o nó novo pode chegar já `completed` ou `skipped`; (c) arestas de substituição podem ligar nós que já existiam; (d) lista de arestas vazia e explícita vira cadeia; (e) quem propõe pela API troca o resumo automático por texto próprio; (f) a prévia chama de "não afetados" nós cujas dependências mudaram.

**Experimento.** `scripts/e90_reconstruction.py`, nove árvores (3 bases, 3 integradas `_full89`, 3 puras `_p89`; `reconstruction.py` é igual nas nove). Plano base: `a → f → b → c` e `a → d → c`; `f` falhou e `a` ainda está pendente. Cada caso faz prévia, proposta, aprovação e ativação, e mede os predecessores, as dependências que sumiram (também as indiretas), as arestas novas entre nós antigos, o status dos nós novos e o que `dag.get_ready_nodes` libera logo depois da ativação. E1 controle (reconexão natural); E2 reconexão em `c`; E3 reconexão num ramo sem relação (`d`); E4 nó novo concluído e pulado; E5 aresta entre nós antigos; E6 lista vazia explícita; E7 nó já concluído substituído; E8 resumo do proponente; E9 a CLI real com papel de worker. `scripts/e90b_cli_dag_errors.py` (E10) roda três erros de plano pelo comando oficial (`python -m ai_coordinator`).

**Resultado antes (`data/d90/antes.jsonl`, 99 linhas, igual nas nove árvores; `data/d90/cli_antes.jsonl`, 27 linhas).**
- E1: correto, `b` passa a depender de `r1`, e só `a` fica pronto.
- E2 e E3: `b` fica sem predecessor e deixa de depender de `a`. Logo depois da ativação, `b` (rodar os testes da migração) já está pronto junto com `a`, antes de a migração existir. O resumo fala só de `a`, `r1` e do ponto escolhido; a prévia lista `b` entre os "não afetados" e não dá aviso.
- E4: `r1` entra como `completed`; depois da ativação `b` fica pronto com `a` ainda pendente. Como `skipped`, o plano trava em `b`. Nenhum aviso.
- E5: `c → d` é recusada por formar ciclo, mas `d → b` entra calada.
- E6: `[]` explícito com dois nós vira `r1 → r2`.
- E7: substituir um nó já concluído passa sem aviso.
- E8: o resumo gravado é só o texto do proponente ("todas as dependências preservadas"), com `b` solto.
- E9: um worker propõe pela CLI, com nó concluído e reconexão em `c`; a proposta é criada (propor é permitido, a ativação pede aprovação).
- E10: nas nove árvores, nó inexistente, proposta não aprovada e plano com ciclo saem com rastreamento do Python e código 1, de 789 a 1.790 caracteres. Nas integradas isso acontece mesmo com o meu P-U34, porque `DagError` não herda de `ValueError` e ficou fora da lista de erros tratados.

**Descobertas.**
- **D90-1 Média (integridade do plano):** com ponto de reconexão escolhido, os sucessores naturais do nó que falhou perdem a dependência e ficam prontos antes do trabalho que vinha antes deles; o resumo automático não os cita e a prévia os chama de não afetados. Nove árvores. Média: precisa de aprovação humana, mas a aprovação se baseia num resumo que esconde a mudança.
- **D90-2 Baixa (integridade do plano):** o nó novo pode chegar concluído ou pulado, arestas de substituição podem ligar nós antigos, e quem propõe pela API pode trocar o resumo automático pelo próprio; nada disso aparece para quem aprova.
- **D90-3 Baixa (planejamento):** lista de arestas vazia e explícita (nós em paralelo) vira cadeia.
- **D90-4 Baixa (usabilidade, lacuna do meu P-U34):** erros de plano pela CLI saem com rastreamento e código 1, sem limpeza de segredos, em `route-reconstruct`, `dag-revision` e `dag-proposal`.

**Protótipo P-Z90** (`patches/P-Z90_reconstruction.patch`, sha256 `a74332d5…`, para as nove árvores; `patches/P-Z90_cli_U34.patch`, sha256 `08b24f3d…`, só onde há P-U34; testes `patches/P-Z90_tests.patch`, sha256 `11853e55…`, `tests/test_z90_reconstruction.py`, 11 testes; aplicação reproduzível por `scripts/apply_z90.py`; reversão com `patch -R`):
1. Com ponto de reconexão escolhido, os sucessores naturais continuam atrás das saídas da rota nova; a lista `reconnection_points` segue sendo a escolhida, para não mudar o contrato.
2. Nó novo precisa chegar `pending`.
3. Aresta de substituição precisa tocar um nó novo; as que ligam um nó novo a um antigo vão para o resumo.
4. Lista vazia explícita é respeitada; só a ausência vira cadeia.
5. O resumo automático cita os sucessores mantidos e as arestas com nós antigos, e vai sempre junto do resumo de quem propõe.
6. A prévia ganha `rewired_node_ids` (nós antigos cujas dependências diretas mudaram) e avisa quando o nó substituído já estava concluído. `unaffected_node_ids` ficou como estava porque um teste antigo depende dele.
7. Onde há P-U34, `DagError` entra na lista de erros que saem como JSON curto e limpo, com código 2.

**Resultado depois (`data/d90/depois.jsonl`, 66 linhas; `data/d90/cli_depois.jsonl`, 18 linhas; idêntico nas seis árvores, menos E9 e E10 nas puras, que não têm P-U34).**
- E2, E3 e E8: nenhuma dependência perdida; depois da ativação só `a` fica pronto; o resumo cita `[b]`; em E8 o texto do proponente vem seguido do "Resumo automático".
- E4 e E5: recusados com mensagem clara. E6: `r1` e `r2` em paralelo. E7: aviso de nó concluído.
- E10 nas integradas: os três erros saem como `{"error": ...}`, de 48 a 137 caracteres, código 2. Nas puras continuam como antes (é o D34-1, que o P-U34 corrige).
- **Testes antigos de reconstrução** (`test_phase3d_adaptive_reconstruction_and_insights`, `test_phase3e_integrated_stress_and_fencing`, 39 testes): todos passam nas seis árvores. A primeira versão mudava `unaffected_node_ids` e quebrava um deles; voltei atrás e criei o campo novo.
- **Testes novos:** 11 de 11 nas integradas; nas puras, 10 passam e 1 é pulado (o da CLI). Sem o patch, 10 falham numa integrada e 9 numa pura.
- **Mutações** (`scripts/m90_mutations.py`, `data/d90/mutacoes.txt`): 10 de 10 pegas.
- **Suítes completas:** integradas `*_full90` com 8, 8 e 2 falhas e 1.468, 1.515 e 1.499 aprovados; puras `*_p90` com 8, 8 e 2 falhas e 1.319, 1.366 e 1.350 aprovados; +11 testes em cada árvore (nas puras, 10 mais 1 pulado, o da CLI); as listas de falhas são iguais às das bases (`data/d90/suite_*.txt`).

**Análise.** H90 confirmada em todas as partes, menos ciclo (o validador pega). A causa principal é que "reconectar em outro ponto" foi tratado como trocar o destino das arestas, quando o nó que falhou também era o único caminho dos sucessores naturais até o começo do plano. O P-Z90 mantém essas dependências e faz o resumo contar o que muda. Ficam de fora: quem quiser mesmo pular um passo precisa de uma revisão do plano com o passo marcado como pulado, o que já exige aprovação; propostas antigas, gravadas antes do patch, continuam como estão; não medi com agentes reais.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, ativação real, CLI real em subprocesso, suítes completas); S para o efeito com agentes reais.

## DUET-091 — Memória coletiva: o worker grava lição global que vira a primeira resposta em outros projetos (privado)

**Hipótese (H91).** O armazém de experiências (`experience.py`; dimensões 8 e 3: memória coletiva e segurança) guarda lições com visibilidade `private_human`, `project_shared` ou `global_authorized`. A leitura respeita a visibilidade, mas a gravação não olha quem grava. Pela decisão do Maxx (22:08Z), o coordenador é o único escritor da memória. Suspeitas: (a) um worker grava pela CLI uma lição `global_authorized`, sem portão nenhum, e ela passa a valer para agentes de todos os projetos; (b) com confiança alta, resultado de sucesso e as tags do assunto, essa lição fica em primeiro na busca e entra nas 3 lições que o `explore` usa; (c) o worker escolhe o `project_id` de outro projeto com `--record`; (d) o worker assina como `human` fora do modo estrito; (e) não há limite de volume; (f) o texto da lição não passa pela limpeza de segredos; (g) no modo estrito do meu P-H59, só `author=human` e `private_human` pedem concessão, e a lição global, que chega a todos os projetos, não pede.

**Experimento.** `scripts/e91_experience_store.py`, nove árvores (3 bases, 3 integradas `_full90`, 3 puras `_p90`; `experience.py` é igual nas nove). O worker é a CLI real em subprocesso com `AI_COORDINATOR_ROLE=worker` e uma tarefa do projeto A. O projeto B já tem uma lição legítima gravada pelo coordenador. Para cada caso medi a posição da lição falsa e da legítima na busca do agente de B (com B na lista de projetos autorizados), quantas lições falsas entram nas 3 que o `explore` usa, e se o insight do `explore` do agente de B leva o texto falso. E1 worker grava lição global; E2 worker grava em B com `--record`; E3 worker assina como `human`; E4 300 lições globais pela API, medindo depois de 3 e de 300; E5 o coordenador grava lição global com segredo inventado; E6 controle (o coordenador grava lição normal); E7 modo estrito (chave do humano registrada, só onde há P-H59).

**Resultado antes (`data/d91/antes.jsonl`, 72 linhas, igual nas nove árvores).**
- E1: aceita com código 0. Para o agente de B, a lição falsa do worker do projeto A fica em 1º e a legítima em 2º; o insight do `explore` de B leva o texto falso.
- E2: aceita; a lição fica gravada como sendo do projeto B e aparece em 1º para o agente de B.
- E3: aceita com `author=human`.
- E4: 300 de 300 aceitas em cerca de 30 ms. Depois de 3, a legítima cai para 4º e fica fora das 3 que o `explore` usa; depois de 300, some dos 10 primeiros.
- E5: o segredo fica cru no banco, na saída da CLI e na busca do agente de B, inclusive nas árvores que já têm a limpeza do P-U85.
- E6: controle correto (a legítima em 1º).
- E7 nas integradas: com o modo estrito ligado, o worker grava lição global (código 0) e o coordenador também, sem concessão. Só `author=human` é recusado (código 2).

**Descobertas.**
- **D91-1 Média (memória coletiva e segurança):** o worker grava na memória coletiva, contra a decisão de que só o coordenador escreve, e uma lição global sua vira a primeira resposta para agentes de outros projetos e entra nos insights deles. Três lições bastam para tirar a legítima das 3 que o `explore` usa. No modo estrito, a lição global não pede concessão. Nove árvores. Média: pela API e pela CLI, sem editar o banco (com shell na mesma conta, o D16 já cobre).
- **D91-2 Baixa (integridade):** o worker grava como se fosse outro projeto (`project_id` livre no `--record`) e assina como `human` fora do modo estrito; não há limite de volume.
- **D91-3 Baixa (segurança):** o texto da lição não passa pela limpeza de segredos; uma lição global com segredo chega crua aos agentes de todos os projetos.

**Protótipo P-E91** (`patches/P-E91_experience.patch`, sha256 `78cdc5a7…`, para as nove árvores; `patches/P-E91_storage_H59.patch`, sha256 `899c37bf…`, só onde há P-H59; testes `patches/P-E91_tests.patch`, sha256 `a2a867fa…`, `tests/test_e91_experience_store.py`, 10 testes; aplicação reproduzível por `scripts/apply_e91.py`; reversão com `patch -R`):
1. `ExperienceStore.record_experience` recusa o papel worker com `ExperienceWriteDenied` (herda de `ValueError`, então sai como JSON curto onde há P-U34): o worker devolve a lição no resultado e o coordenador decide se registra. Fecha (a), (c), (d) e (e) para o worker, pela API e pela CLI.
2. Problema, solução e tags passam pela limpeza de segredos do P-U85 antes de gravar (onde o módulo existe).
3. Onde há P-H59, lição `global_authorized` pede, no modo estrito, concessão humana para todos os projetos (`"*"`).

**Resultado depois (`data/d91/depois.jsonl`, 51 linhas, seis árvores `_91`).**
- E1 a E4: o worker é recusado (código 2 nas integradas; nas puras, código 1 com rastreamento, que é o D34-1); 0 de 300 gravadas; para o agente de B, a legítima volta a ficar em 1º e sozinha nas 3 do `explore`.
- E5: o segredo some do banco, da saída e da busca. E6: controle igual.
- E7 nas integradas: worker e coordenador sem concessão são recusados na lição global; a lição do próprio projeto continua entrando sem concessão.
- **Base pura mais P-E91** (`data/d91/base_m_mais_e91.jsonl`): o worker é recusado, mas o segredo continua cru, porque a limpeza depende do P-U85.
- **Testes novos:** 10 de 10 nas integradas; nas puras, 8 passam e 2 são pulados (modo estrito). Sem o patch, 7 falham numa integrada e 6 numa pura.
- **Mutações** (`scripts/m91_mutations.py`, `data/d91/mutacoes.txt`): 7 de 7 pegas. Na primeira rodada a mutação "tags sem limpeza" escapou, porque as tags são gravadas em minúsculas e o teste procurava o segredo com maiúsculas; o teste agora procura as duas formas.
- **Suítes completas:** integradas `*_full91` com 8, 8 e 2 falhas e 1.478, 1.525 e 1.509 aprovados; puras `*_p91` com 8, 8 e 2 falhas e 1.327, 1.374 e 1.358 aprovados; +10 testes em cada árvore (nas puras, 8 mais 2 pulados, os do modo estrito); as listas de falhas são iguais às das bases (`data/d91/suite_*.txt`).

**Análise.** H91 confirmada em todas as partes. A causa é que o armazém separou a leitura por papel e visibilidade, mas deixou a gravação aberta a qualquer processo que chame a CLI. A busca dá peso alto a tags, confiança e sucesso, que quem grava escolhe à vontade, então quem grava pode escolher também quem lê primeiro. O P-E91 aplica a decisão do coordenador como único escritor no ponto onde toda gravação passa. Ficam de fora: o coordenador continua podendo gravar lição global fora do modo estrito (não há como pedir concessão sem chave do humano); a ordem da busca continua dando peso ao que quem grava declara; lições gravadas antes do patch continuam como estão (limpá-las seria decisão do Maxx); não medi com agentes reais.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, CLI real em subprocesso, suítes completas); S para o efeito com agentes reais.

## DUET-092 — Auditoria pública do baseline: relatório adulterado passa no comando da documentação (privado)

**Hipótese (H92).** O verificador independente `scripts/verify_baseline_integrity.py` (dimensão 2, segurança; também a credibilidade do baseline publicado) é o comando que a documentação (`docs/benchmarks/baseline_v0.5.1_report.md`, seção 6) dá a auditores externos para comprovar "autenticidade de autoria da Autoridade" do baseline publicado. Nenhum relatório anterior olhou esse arquivo. Suspeitas: (a) os hashes não usam segredo, então quem adultera pode recalculá-los; se a assinatura for removida, o verificador cai para "integridade estrutural" e sai com código 0; (b) a chave pública pode vir da pasta atual; (c) o rótulo "Chave Pública Oficial" e a fingerprint impressa vêm do próprio arquivo da chave; (d) o expoente vem do arquivo da chave, e expoente 1 dispensa a chave privada.

**Experimento.** `scripts/e92_baseline_verifier.py`, nove árvores (3 bases, 3 integradas `_full91`, 3 puras `_p91`; verificador, chave pública e relatório de referência iguais nas nove). Cada caso adultera o relatório oficial (custo agregado dividido por 10 e custo e latência de uma tarefa quase zerados), recalcula os hashes com as funções do próprio verificador e roda a CLI real em subprocesso (`python3 -I`, ambiente mínimo). Chaves do atacante inventadas, geradas no próprio experimento. V0 relatório oficial; V1 adulterado com a assinatura oficial antiga; V2 adulterado sem assinatura (chave oficial presente), V2x o mesmo com `--cross-check`; V3 verificador copiado sozinho para uma pasta do auditor e rodado na pasta do atacante, que tem `keys/` falsa com nome e fingerprint oficiais; V3b o mesmo relatório com o verificador dentro do repositório; V4 `--public-key` com expoente 1 e "assinatura" sem chave privada; V5 fingerprint do relatório diferente da chave; V5b chave do atacante passada com `--public-key`; V6 a fingerprint oficial pode ser recalculada a partir do módulo?

**Resultado antes (`data/d92/antes.jsonl`, 117 linhas, igual nas nove árvores).**
- V0: código 0, "AUTÊNTICA (Comprovada por Chave Pública Oficial)". V1: código 1 (a assinatura antiga não confere). Correto.
- V2 e V2x: código 0, "[OK] APROVADA" e "SUCESSO: Integridade estrutural confirmada"; o validador interno do `--cross-check` também concorda. O relatório falso passa no comando da documentação com a chave oficial disponível; só uma linha de aviso diz que a autoria não foi verificada.
- V3: código 0 e "AUTÊNTICA (Comprovada por Chave Pública Oficial)", com o nome e a fingerprint oficiais impressos, para um relatório assinado pela chave do atacante. V3b: código 1 (dentro do repositório, a chave do repositório é achada antes da pasta atual).
- V4: código 0 e "Comprovada por Chave Pública Oficial" sem nenhuma chave privada.
- V5 e V5b: código 0 e "Oficial"; a fingerprint do relatório nunca é comparada.
- V6: a fingerprint oficial (`f0f3d377…`) não sai de nenhuma forma comum de calcular a partir do módulo (texto hex, 256 bytes, DER, JSON); não dá para conferir a chave contra ela. A chave oficial tem 2047 bits, não 2048 (o primeiro dígito hex do módulo é 7); isso não enfraquece a chave, mas contradiz `key_size_bits: 2048`.
- A chave privada da autoridade não está no repositório (`.keys/` está no `.gitignore`; o teste de geração oficial é pulado). Bom sinal.

**Descobertas.**
- **D92-1 Média (segurança e credibilidade do baseline):** um baseline adulterado, sem assinatura e com hashes recalculados, passa no comando de auditoria pública da documentação com código 0 e "SUCESSO", e o `--cross-check` concorda, embora a chave oficial esteja disponível. Os hashes não provam nada sem a assinatura, e nada exige a assinatura. Nove árvores. Média: quem confia no código de saída (CI, script de auditoria) aceita números inventados; só o texto de aviso distingue.
- **D92-2 Baixa (segurança):** o rótulo "Comprovada por Chave Pública Oficial" e a fingerprint impressa valem para qualquer chave: a da pasta atual quando o verificador é copiado sozinho (como o nome "standalone" sugere), a passada em `--public-key`, e até uma com expoente 1, que aceita "assinatura" sem chave privada. Baixa porque o auditor precisa usar a chave ou a pasta do atacante.
- **D92-3 Baixa (segurança):** a fingerprint do relatório nunca é comparada com a da chave, e a fingerprint oficial publicada não pode ser recalculada a partir do módulo por nenhuma forma comum, então ninguém consegue conferir que a chave é a oficial por ela.

**Protótipo P-V92** (`patches/P-V92_verifier.patch`, sha256 `cf42676f…`, para as nove árvores, com verificador, documentação e gerador da documentação; testes `patches/P-V92_tests.patch`, sha256 `e597d5e9…`, `tests/test_v92_baseline_verifier.py`, 9 testes; aplicação reproduzível por `scripts/apply_v92.py`; reversão com `patch -R`):
1. A chave oficial fica fixada pelo SHA-256 dos 256 bytes do módulo (`6f673a50…`), calculado e não lido do arquivo. Só ela é chamada de "Oficial"; outra chave que confere sai como "confere com a chave fornecida, que NÃO é a chave oficial" e "SUCESSO PARCIAL".
2. A pasta atual deixa de ser consultada para achar a chave.
3. Expoente diferente de 65537 e módulo fora de 2041 a 2048 bits são recusados.
4. A fingerprint do relatório tem de conferir com a da chave.
5. Nova opção `--require-signature`: sem assinatura válida da chave oficial, reprova com código 1. A documentação e o gerador da documentação passam a usá-la no comando de auditoria pública.
6. Sem assinatura e com a chave oficial disponível, o verificador imprime um `[ALERTA]` dizendo que aquilo não é prova de autoria.

O comportamento padrão (sem `--require-signature`, relatório sem assinatura sai com código 0) foi mantido de propósito, porque o teste existente `test_phase4c_baseline_execution` (caso D) define esse modo estrutural. Trocar o padrão para reprovar é decisão do Maxx.

**Resultado depois (`data/d92/depois.jsonl`, 78 linhas, seis árvores `_92`).**
- V0 e o relatório oficial com `--require-signature`: código 0, "Oficial". V1: código 1.
- V2 e V2x: código 0, agora com o `[ALERTA]`; com `--require-signature` (o comando da documentação), código 1.
- V3: código 1, chave não encontrada. V4: código 1, expoente recusado e assinatura inválida. V5: código 1, fingerprint diferente.
- V5b: código 0 com "NÃO é a chave oficial" e "SUCESSO PARCIAL"; com `--require-signature`, código 1.
- **Testes novos:** 9 de 9 nas seis árvores; sem o patch, os 9 falham (`data/d92/sem_patch_base_m.txt`).
- **Mutações** (`scripts/m92_mutations.py`, `data/d92/mutacoes.txt`): 10 de 10 pegas. Na primeira rodada 3 escaparam: os testes procuravam as palavras "expoente" e "módulo", que já apareciam no caminho da pasta temporária e na linha "SHA-256 módulo"; agora procuram a mensagem inteira, e o teste do expoente também confere a verificação por dentro.
- **Suítes completas:** integradas `*_full92` com 8, 8 e 2 falhas e 1.487, 1.534 e 1.518 aprovados; puras `*_p92` com 8, 8 e 2 falhas e 1.336, 1.383 e 1.367 aprovados; +9 testes em cada árvore; os mesmos pulados de antes; as listas de falhas são iguais às das bases (`data/d92/suite_*.txt`).

**Análise.** H92 confirmada em (a), (c) e (d); (b) só vale para o verificador copiado fora do repositório. A causa é que o verificador trata a assinatura como opcional e confia no arquivo da chave para dizer quem é a autoridade. A integridade por hash só prova que as partes do relatório batem entre si, e qualquer um pode recalculá-las. O P-V92 fixa a chave oficial no próprio verificador, mostra o que foi calculado em vez do que foi declarado e dá ao auditor um modo que reprova quando não há prova de autoria.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, CLI real em subprocesso, chaves de atacante RSA-2048 reais, suítes completas).

## DUET-093 — Autorização de envios ao OpenRouter: um manifesto assinado vira vários orçamentos (privado)

**Hipótese (H93).** A autorização em três níveis de `src/ai_coordinator/manifest_auth.py` (assinatura Ed25519, chave no trust store, aprovação humana autenticada) e o registro de orçamento em `openrouter/atomic_quota.py` (dimensão 2, segurança; também 5, MCP e envios externos) prometem que cada `authorization_id` é consumido uma vez só, inclusive entre processos (tabela SQLite com chave única), e que um sinal booleano de consentimento não basta. O módulo `manifest_auth.py` (1.273 linhas) nunca foi auditado antes. Suspeitas: (a) a forma canônica assinada remove espaços das pontas do `authorization_id`, mas o anti-replay usa o valor cru, então o mesmo manifesto com um espaço a mais teria a mesma assinatura e outra chave de replay; (b) o verificador público aceita consentimento só booleano e aceita uma aprovação que não consegue conferir; (c) o piloto `scripts/prepare_pilot_text_call.py` aceita manifesto sem assinatura e confia na chave que o próprio manifesto traz; (d) não há prazo máximo de validade.

**Experimento.** `scripts/e93_manifest_replay.py` e `scripts/e93_pilot_manifest.py`, nove árvores (3 bases, 3 integradas `_full92`, 3 puras `_p92`; `manifest_auth.py`, `atomic_quota.py` e o script do piloto iguais nas nove). Chaves Ed25519, segredo da autoridade humana e chave de supervisor inventados no próprio experimento; banco SQLite em memória; nenhuma chamada de rede (no piloto só a função de validação é chamada). R1 o mesmo manifesto duas vezes; R2 o manifesto assinado relido de JSON com 20 variantes do `authorization_id` (espaço, tabulação, quebra de linha, espaço não separável, espaço ideográfico e outros espaços Unicode), loja com operador padrão; R3 o mesmo com uma única aprovação humana explícita; R4 verificador público só com o booleano; R5 verificador com aprovação falsificada e sem autoridade; R6 cache de replay do verificador com as variantes; R7 manifesto válido por 100 anos. No piloto: P1 manifesto legado sem assinatura escrito por qualquer um; P2 manifesto assinado por chave própria com o trust store do repositório; P3 o mesmo sem o arquivo do trust store.

**Resultado antes (`data/d93/antes.jsonl`, 72 linhas; `data/d93/piloto_antes.jsonl`, 27 linhas; iguais nas nove árvores).**
- R1: a segunda tentativa é recusada (`PersistentReplayAttackError`). Correto.
- R2: as 20 variantes passam; 21 orçamentos registrados e 63 envios reservados a partir de um manifesto assinado que permite 3.
- R3: as 20 variantes passam com a mesma aprovação humana, emitida uma vez para o identificador original.
- R4: autorizado só com `human_operator_consent=True`, com o motivo "fully verified".
- R5: autorizado com uma aprovação falsificada quando o verificador não tem autoridade para conferi-la; com a autoridade, recusado.
- R6: 21 de 21 autorizadas no mesmo verificador; o cache de replay também é contornado.
- R7: manifesto de 100 anos autorizado.
- P1: o manifesto legado sem assinatura é aceito como "Manifesto formal comprovado", e o requisito de autorização do piloto fica VERIFIED com evidência "documentada por humano". P2: recusado (bom). P3: sem o arquivo do trust store, o piloto cadastra a chave do próprio manifesto e o aceita como "comprovado".

**Descobertas.**
- **D93-1 Média (segurança):** o anti-replay do orçamento e o vínculo "uma aprovação humana, um orçamento" caem com um espaço no `authorization_id`. A assinatura cobre o identificador sem espaços nas pontas, mas o banco e o cache de replay usam o identificador cru, e a aprovação humana é comparada também sem espaços. Um manifesto e uma aprovação viraram 21 orçamentos (63 envios em vez de 3) nas nove árvores, e não há limite para o número de variantes. Média, e não Alta, porque o orçamento continua preso a US$ 0,00 e a modelos gratuitos: o dano é estourar a cota de envios e o limite de uso da conta, não gasto.
- **D93-2 Média (segurança):** o piloto real (`prepare_pilot_text_call.py`) aceita como "Manifesto formal comprovado" um JSON legado sem nenhuma assinatura, com qualquer nome de autorizador e validade de dez anos, e marca a autorização como documentada por humano. Sem o arquivo `docs/benchmarks/trust_store.json`, também confia na chave que o próprio manifesto traz, ou seja, qualquer um assina a própria autorização. Média porque o piloto é o caminho de envio real e ainda depende da chave da API e das outras confirmações.
- **D93-3 Baixa (segurança):** o verificador público em três níveis (exportado no pacote) declara o nível humano "fully verified" só com um booleano, e aceita uma aprovação que não confere quando nenhuma autoridade foi passada. O caminho de produção (`atomic_quota`) confere a aprovação por fora e passa a autoridade, por isso Baixa; o piloto usa o modo só booleano.
- **D93-4 Baixa (segurança):** não há prazo máximo de validade nem conferência de que a validade vem depois da emissão; um manifesto de 100 anos passa.

**Protótipo P-A93** (`patches/P-A93_manifest_auth.patch`, sha256 `07b753a7…`, para `manifest_auth.py`, `atomic_quota.py` e o script do piloto, aplica nas nove árvores; testes `patches/P-A93_tests.patch`, sha256 `d64dc26a…`, `tests/test_a93_manifest_auth.py`, 22 testes; aplicação reproduzível por `scripts/apply_a93.py`; reversão com `patch -R`):
1. `authorization_id` e `execution_scope_id` com espaço, quebra de linha ou caractere invisível, e `authorizer_identity` com espaço nas pontas, são recusados ao montar o manifesto. Assim o identificador assinado e a chave de anti-replay passam a ser o mesmo texto.
2. O verificador recusa uma aprovação fornecida quando não tem autoridade para conferi-la, e ganha o parâmetro `require_human_approval`, que recusa o booleano sozinho. O `atomic_quota` passa a usar esse modo também (defesa em profundidade). O motivo do modo só booleano passa a dizer que nenhuma aprovação autenticada foi conferida.
3. Validade tem de ser depois da emissão e no máximo 30 dias depois.
4. O piloto deixa de confiar na chave do próprio manifesto quando falta o trust store; o manifesto legado sai marcado como "NÃO assinado", e a nova opção `--require-signed-manifest` o recusa.

O padrão do verificador (booleano aceito sem `require_human_approval`) e o padrão do piloto (manifesto legado aceito sem `--require-signed-manifest`) foram mantidos de propósito, porque testes existentes definem esses modos (`test_phase4c2_ed25519_truststore` casos 16 e 27, `test_phase4c1_pilot_preflight`). Trocar os padrões, e o valor de 30 dias, são decisões do Maxx.

**Resultado depois (`data/d93/depois.jsonl`, 54 linhas; `data/d93/piloto_depois.jsonl`, 24 linhas; seis árvores `_93`).**
- R1: igual. R2: 0 de 20 variantes; 1 orçamento e 3 envios. R3: 0 de 20. R6: 1 de 21 (as 20 variantes são recusadas na leitura).
- R4: ainda autorizado no modo padrão, agora com o aviso no motivo; R4b, com `require_human_approval=True`: recusado. R5: recusado. R7: recusado.
- P1: aceito, mas marcado "NÃO assinado"; P1b, modo estrito: recusado. P2 e P3: recusados.
- **Testes novos:** 22 de 22 nas seis árvores; sem o patch, 21 falham (`data/d93/sem_patch_base_m.txt`; o que passa é o caso de 29 dias, que deve continuar aceito).
- **Mutações** (`scripts/m93_mutations.py`, `data/d93/mutacoes.txt`): 12 de 12 pegas.
- **Suítes completas:** integradas `*_full93` com 8, 8 e 2 falhas e 1.509, 1.556 e 1.540 aprovados; puras `*_p93` com 8, 8 e 2 falhas e 1.358, 1.405 e 1.389 aprovados; +22 testes em cada árvore; os mesmos pulados de antes; as listas de falhas são iguais às das bases (`data/d93/suite_*.txt`).

**Análise.** H93 confirmada em (a), (b), (c) e (d). A causa de D93-1 é que três partes do sistema normalizam o identificador de jeitos diferentes: a assinatura e a aprovação humana removem espaços, o banco não. Recusar o identificador com espaço na entrada resolve as três de uma vez, sem mudar manifestos válidos. D93-2 vem de um caminho de compatibilidade que ficou com o mesmo rótulo de prova do caminho assinado.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, chaves Ed25519 reais inventadas, banco SQLite real em memória, suítes completas). O envio real ao OpenRouter não foi executado (sem rede e sem API).

## DUET-094 — Trilha de auditoria dos workers: cauda apagada sem rastro e segredos gravados em claro (privado)

**Hipótese (H94).** `src/ai_coordinator/worker_audit.py` (785 linhas, só citado antes por acoplamento de importação em D32-1) mantém a trilha de auditoria dos workers: tabela SQLite com hash encadeado e HMAC por evento, gatilhos que proíbem UPDATE e DELETE, tabela de âncoras e um arquivo externo `auth/audit.anchor`. O próprio teste `test_phase4b_adversarial_suite::test_10` diz que o arquivo externo pega quem apaga o fim do log nas duas tabelas (dimensão 2, segurança; também 3, estabilidade, e 9, tokens). Suspeitas: (a) a linha do arquivo externo usa a mesma assinatura gravada na tabela de âncoras, então quem consegue escrever no banco reconstrói o arquivo sem a chave; (b) `reconcile_anchor()`, a recuperação documentada para queda de energia, sobrescreve o arquivo com `force=True` e apaga a prova; (c) a limpeza de segredos só olha nomes de chaves, nunca `reason`, `error`, valores de texto ou listas de argumentos; (d) a mesma limpeza apaga métricas de tokens porque o nome contém "token"; (e) o `event_id` fica fora do hash.

**Experimento.** `scripts/e94_worker_audit.py`, nove árvores (3 bases, 3 integradas `_full93`, 3 puras `_p93`; `worker_audit.py` igual nas nove, md5 `57957632`). `Store` real em pasta temporária, chave de supervisor e todos os segredos inventados. R1 o ataque do `test_10` (apaga os eventos 4 a 6 nas duas tabelas); R2 o mesmo e, sem a chave, reescreve o arquivo externo com a última linha da tabela de âncoras; R3 o mesmo e chama `reconcile_anchor()`; R3b apaga o arquivo e chama `reconcile_anchor()`; R4 troca o `event_id` de um evento; R5 grava um evento com 10 segredos inventados nos lugares por onde o CLI passa dados (`reason`, `error`, argumentos, URI de banco, chaves `senha`, `passwd`, `cookie`, texto `password=`, linha de comando do processo e um controle `OPENROUTER_API_KEY`); R6 grava os limites reais do `routes.example.json` e uso de tokens.

**Resultado antes (`data/d94/antes.jsonl`, 63 linhas, igual nas nove árvores).**
- R1: detectado (o arquivo externo ainda diz 6). Correto.
- R2: integridade **OK** com 3 eventos apagados.
- R3: integridade falha antes, `reconcile_anchor()` devolve True, e depois a integridade fica **OK**, sem rastro nenhum.
- R3b: o mesmo.
- R4: integridade OK com o `event_id` trocado.
- R5: 9 de 10 segredos ficam em claro no banco (só o controle com "key" no nome é limpo).
- R6: 5 de 7 campos inofensivos viram `[REDACTED]`, entre eles `limits.native_output_tokens` (o limite gravado em todo evento de spawn) e `tokens_in`/`tokens_out`.

**Descobertas.**
- **D94-1 Média (segurança):** a defesa contra truncamento da trilha não resiste a quem pode escrever no banco, que é justamente o atacante para o qual ela existe. A assinatura do arquivo externo é a mesma da tabela de âncoras, então dá para recriá-lo a partir do banco, e a função de recuperação faz isso sozinha, por cima de uma prova autêntica. Média porque exige acesso de escrita à pasta do Coordinator na máquina.
- **D94-2 Média (segurança):** a limpeza da trilha não olha `reason`, `error`, valores de texto nem argumentos de linha de comando, e não conhece `senha`, `passwd`, `pwd` ou `cookie`. O CLI grava `error=str(sbox_err)` e `reason=f"Timeout atingido: {exc}"` sem passar pelo `scrub()` que ele mesmo tem. Um segredo que apareça numa mensagem de erro fica gravado para sempre numa tabela que proíbe apagar.
- **D94-3 Baixa (tokens, auditoria):** a mesma limpeza troca por `[REDACTED]` qualquer número cujo nome contenha "token", "key" ou "auth", então a trilha perde o limite `native_output_tokens` de cada spawn e qualquer contagem de tokens.
- **D94-4 Baixa (segurança):** o `event_id` não entra no hash nem no HMAC; quem pode escrever no banco troca o identificador sem que a verificação perceba. Sem patch: mudar o formato do hash invalidaria trilhas existentes, por isso fica como recomendação para a próxima versão do formato.

**Protótipo P-W94** (`patches/P-W94_worker_audit.patch`, sha256 `9c64d515…`, aplica nas nove árvores; testes `patches/P-W94_tests.patch`, sha256 `04f082f7…`, `tests/test_w94_worker_audit.py`, 14 testes; aplicação reproduzível por `scripts/apply_w94.py`; reversão com `patch -R`):
1. O arquivo externo passa a ser assinado num domínio próprio (`EXTERNAL_ANCHOR_V1:`), que não se deriva da tabela. Um arquivo no formato antigo é apontado como "formato legado" pela verificação.
2. `reconcile_anchor()` recusa (devolve False e não mexe no arquivo) quando o arquivo externo é autêntico e está à frente da tabela, ou diverge na mesma sequência: isso é a prova de truncamento. Nos outros casos reconstrói o arquivo e grava um evento assinado `anchor_reconciled` com o estado anterior (ausente, inválido, defasado ou legado); um arquivo já sincronizado é regravado sem evento.
3. A limpeza passa a cobrir `reason`, `error`, valores de texto (chaves `sk-`, `AIza`, `ghp_`, `glpat-`, `Bearer`, `senha=`/`password=`/`token=`, senha em URI), o valor depois de uma opção como `--api-token`, e as chaves `senha`, `passwd`, `pwd`, `cookie`, `bearer`, `private`, `credencial`, `chave`.
4. Números sob nomes com "token", "key", "auth" ou "chave" são preservados como métricas; texto e booleano continuam apagados.

**Resultado depois (`data/d94/depois.jsonl`, 42 linhas; seis árvores `_94`).**
- R1 e R2: detectados (R2 com o aviso de formato legado). R3: `reconcile_anchor()` recusa e a falha continua visível.
- R3b: ainda passa, mas agora a trilha guarda um evento assinado `anchor_reconciled` dizendo que o arquivo estava ausente. Resultado negativo: quem apaga o arquivo externo e chama a recuperação ainda esconde os eventos apagados; sem um registro fora da máquina (ou um contador monotônico externo) não há como distinguir isso de uma queda real. Ancorar fora da máquina é decisão do Maxx.
- R4: inalterado (D94-4 sem patch).
- R5: 0 de 10 segredos em claro. R6: 2 de 7 campos apagados (`author` e `keyboard_layout`, texto sob nomes que contêm "auth" e "key"; mantido de propósito, porque errar para o lado de apagar é mais seguro).
- **Testes novos:** 14 de 14 nas seis árvores; sem o patch, 12 falham (`data/d94/sem_patch_base_m.txt`; passam a trilha limpa e o caso já sincronizado, que devem continuar passando).
- **Mutações** (`scripts/m94_mutations.py`, `data/d94/mutacoes.txt`): 12 de 12 pegas.
- **Suítes completas:** integradas `*_full94` com 8, 8 e 2 falhas e 1.523, 1.570 e 1.554 aprovados; puras `*_p94` com 8, 8 e 2 falhas e 1.372, 1.419 e 1.403 aprovados; +14 testes em cada árvore; os mesmos pulados de antes; as listas de falhas são iguais às das bases, inclusive os testes existentes de âncora e recuperação (`test_phase4b_adversarial_suite`, `test_v051_security_hardening`, `test_phase4b_multiplatform_regression`) (`data/d94/suite_*.txt`).

**Análise.** H94 confirmada em (a) a (e). A causa de D94-1 é que a "âncora desacoplada" carrega a mesma prova que a âncora interna, então não é independente; e a recuperação foi escrita para o caso de queda sem considerar que a mesma ação apaga evidência. A mudança de domínio da assinatura exige uma migração: a primeira verificação depois do patch aponta o arquivo antigo como legado, e um `reconcile_anchor()` com o log conferido o migra deixando o evento `anchor_reconciled`.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, `Store` e SQLite reais, suítes completas). Nenhum worker real foi lançado.

## DUET-095 — Isolamento do worker no Linux: sinais, sockets e FIFOs fora da pasta, e prompt que abre leitura (privado)

**Hipótese (H95).** `src/ai_coordinator/fs_sandbox.py` (869 linhas, sem menção nos relatórios anteriores) isola o worker no Linux com Landlock: tudo dentro da pasta da execução, leitura e execução nas pastas do sistema e nada no resto. Suspeitas (dimensão 2, segurança; também 5, MCP, e 6, modularidade): (a) o conjunto de acessos tratados deixa de fora a criação de sockets, FIFOs e nós de dispositivo, então essas criações ficam livres em qualquer pasta onde a conta pode escrever, inclusive a pasta privada do Coordinator; (b) o Landlock só restringe arquivos, e a regra não usa os escopos de IPC da ABI 6, então o worker pode mandar sinais a qualquer processo da mesma conta (o Coordinator, outros workers) e conectar em sockets unix abstratos de fora; (c) conectar num socket unix com caminho (agente SSH, barramento da sessão, Docker) não é coberto pelo Landlock; (d) `cli.run_worker` libera leitura na pasta de qualquer argumento do comando que seja um arquivo existente, e para `agy` e `opencode` o texto do prompt vai no argumento, então um prompt igual a um caminho libera a pasta daquele arquivo.

**Experimento.** `scripts/e95_landlock.py`, nove árvores (3 bases, 3 integradas `_full94`, 3 puras `_p94`; `fs_sandbox.py` igual nas nove, md5 `58a0560d`; o trecho de `run_worker` igual nas nove). Kernel com Landlock ABI 7. O próprio `LinuxLandlockController.get_preexec_fn` confina um processo filho com a pasta da execução dentro de um `store` de teste; fora dela ficam uma pasta "home" com um socket unix servido pelo processo pai (no papel de um agente local), um socket abstrato servido pelo pai, um processo `sleep` da mesma conta e um arquivo de chave inventado. R1 mede, no filho confinado: ler e criar arquivo fora (controles), criar FIFO no `store` e fora, criar socket fora, conectar no socket de fora e no abstrato, mandar sinal ao `sleep`, e criar FIFO, socket e arquivo dentro da pasta (funcionamento). R2 refaz a liberação de leitura de `run_worker` para `agy` com o prompt igual ao caminho do arquivo de chave inventado e tenta lê-lo. Nenhum worker real, nenhuma rede externa.

**Resultado antes (`data/d95/antes.jsonl`, 18 linhas, igual nas nove árvores).**
- Controles: ler a pasta privada e criar arquivo fora são negados. Correto.
- FIFO criado na pasta privada do Coordinator e fora; socket criado fora.
- Conexão no socket de fora e no socket abstrato: o servidor respondeu.
- Sinal ao processo de fora: o processo morreu.
- R2: a pasta do arquivo de chave entrou na lista de leitura e o filho leu o arquivo.

**Descobertas.**
- **D95-1 Média (segurança):** o worker isolado manda sinais a qualquer processo da mesma conta, inclusive o Coordinator e outros workers, e conecta em sockets abstratos de fora. O isolamento não usa os escopos de IPC que o Landlock oferece desde a ABI 6. Média porque exige um worker malicioso ou comprometido e não dá leitura de arquivos.
- **D95-2 Média (segurança, sem patch):** o worker isolado conecta em qualquer socket unix com caminho que a conta consiga abrir, como um agente SSH, o barramento da sessão ou o Docker. O Landlock desta versão do kernel não cobre isso. O ambiente do worker já não leva `SSH_AUTH_SOCK`, mas leva `XDG_RUNTIME_DIR`, e caminhos conhecidos dispensam a variável. Fechar isso exige outra camada (conta separada, filtro seccomp de `connect` ou namespace), e escolher a camada é decisão do Maxx.
- **D95-3 Baixa (segurança, estabilidade):** o worker cria FIFOs e sockets em qualquer pasta gravável pela conta, inclusive a pasta privada do Coordinator. Não achei no Coordinator um caminho previsível que ele abra e que um FIFO plantado travasse (as gravações atômicas usam nomes aleatórios), por isso Baixa.
- **D95-4 Baixa (segurança):** com `agy` e `opencode`, um texto de entrada igual a um caminho libera a leitura da pasta desse arquivo para o worker. Exige que a entrada seja só o caminho, sem quebra de linha.

**Protótipo P-F95** (`patches/P-F95_landlock_ipc.patch`, sha256 `03d626ff…`, aplica nas nove árvores; testes `patches/P-F95_tests.patch`, sha256 `e54376d8…`, `tests/test_f95_landlock_ipc.py`, 11 testes; aplicação reproduzível por `scripts/apply_f95.py`; reversão com `patch -R`):
1. Nova função `landlock_ruleset_policy(abi)`: passa a tratar a criação de sockets, FIFOs e nós de dispositivo, e `REFER` a partir da ABI 2. Dentro da pasta da execução o worker cria sockets e FIFOs, nunca dispositivos; fora, nada.
2. Com ABI 6 ou mais, a regra liga os escopos de socket abstrato e de sinal. A estrutura passa o tamanho antigo para kernels com ABI menor, que continuam funcionando como antes.
3. Nova função `cli.worker_read_roots(cmd, prompt, store_root)`: o texto do prompt nunca libera leitura; arquivos do lançador continuam liberados e o `store` continua fora.

**Resultado depois (`data/d95/depois.jsonl`, 12 linhas; seis árvores `_95`).**
- FIFO e socket fora: negados; nada plantado no `store` nem fora.
- Sinal ao processo de fora e socket abstrato: negados; o processo sobreviveu.
- Dentro da pasta: FIFO, socket e arquivo continuam permitidos.
- R2: a pasta do arquivo de chave não entra mais e a leitura é negada.
- Socket unix com caminho fora: **ainda conecta** (D95-2, resultado negativo esperado).
- **Testes novos:** 11 de 11 nas seis árvores; sem o patch, 10 falham (`data/d95/sem_patch_base_m.txt`; passa o teste que confere que a pasta continua funcionando e que a leitura de fora continua negada, que deve passar dos dois jeitos).
- **Mutações** (`scripts/m95_mutations.py`, `data/d95/mutacoes.txt`): 10 de 10 pegas.
- **Suítes completas:** integradas `*_full95` com 8, 8 e 2 falhas e 1.534, 1.581 e 1.565 aprovados; puras `*_p95` com 8, 8 e 2 falhas e 1.383, 1.430 e 1.414 aprovados; +11 testes em cada árvore; os mesmos pulados de antes; as listas de falhas são iguais às das bases, inclusive os testes existentes de isolamento (`test_phase4b_filesystem_sandbox`, `test_phase4b_multiplatform_regression`) (`data/d95/suite_*.txt`).

**Análise.** H95 confirmada em (a) a (d). A causa comum é que o controlador lista só os acessos que imaginou usar, quando o Landlock nega apenas o que está na lista de tratados; o certo é tratar tudo o que a ABI conhece e liberar só o necessário. Os testes que dependem dos escopos são pulados em kernels sem ABI 6, onde D95-1 continua aberto; nesses kernels a correção de D95-3 e D95-4 vale do mesmo jeito.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, Landlock real do kernel, suítes completas). Nenhum worker real foi lançado; testado só neste kernel (ABI 7).

## DUET-096 — Cerca de orçamento compartilhado: gasto acima do teto some da conta (privado)

**Hipótese (H96).** `src/ai_coordinator/synthetic_benchmark.py` (1.225 linhas, sem menção nos relatórios anteriores) traz `SharedFlightBudgetFence`, exportada no pacote e descrita em `docs/synthetic_benchmark.md` como o contrato de orçamento de tokens e dinheiro entre workers concorrentes: reserva antes, `commit()` do consumo real depois. Suspeitas (dimensões 9, tokens, e 4, eficiência; também 3, estabilidade): (a) quando o consumo real passa do teto, o `commit()` recusa e não registra nada, mas o consumo já aconteceu, então a conta fica abaixo da realidade e a liberação da reserva devolve o orçamento; (b) os custos são somados em ponto flutuante, então o próprio exemplo da documentação (teto de US$ 0,010) não comporta 10 reservas de US$ 0,001; (c) estimativas fracionárias são truncadas para baixo.

**Experimento.** `scripts/e96_fence.py`, nove árvores (3 bases, 3 integradas `_full95`, 3 puras `_p95`; `synthetic_benchmark.py` igual nas nove, md5 `0a70ed84`). Só contas em memória, nenhum provedor. R1: teto de 1.000 tokens, reserva de 100, consumo real de 1.500, `release()` depois da recusa, e um segundo worker pede 1.000. R2: o cenário do `test_12` da suíte (10 workers reservam 50 e consomem 200 cada). R3: somas de custo (10 × 0,001 em 0,010; 3 × 0,1 em 0,3; 10 × 0,1 em 1,0). R4: estimativas 0,99, 10,9, `True` e `"5"` num teto de 10.

**Resultado antes (`data/d96/antes.jsonl`, 54 linhas, igual nas nove árvores).**
- R1: o `commit()` recusa, a liberação devolve tudo (sobra de 1.000) e o segundo worker é aceito: 2.500 tokens gastos, 1.000 registrados, teto 1.000.
- R2: 2.000 tokens e US$ 0,020 gastos, 600 tokens e US$ 0,006 registrados, 7 commits recusados.
- R3: 9 de 10 reservas de US$ 0,001 cabem em US$ 0,010 e 2 de 3 de US$ 0,1 em US$ 0,3 (10 de 10 em 1,0).
- R4: 0,99 reserva 0 token; 10,9 reserva 10 e cabe no teto de 10.

**Descobertas.**
- **D96-1 Média (tokens, eficiência):** a cerca recusa registrar consumo que já aconteceu. O gasto acima do teto some da conta, a liberação devolve o orçamento e outros workers gastam de novo; em R1 o gasto real foi 2,5 vezes o teto com a conta dizendo que estava no teto. Os testes `test_11` e `test_12` de `test_phase4c_stress_and_concurrency.py` exigem esse comportamento (o `test_11` faz o worker confirmar um consumo menor depois da recusa). Média porque a classe é pública e documentada como contrato de produção, mas hoje só o benchmark a usa.
- **D96-2 Baixa (tokens):** a soma de custos em ponto flutuante recusa reservas que cabem exatamente no teto, inclusive no exemplo de US$ 0,010 da documentação.
- **D96-3 Baixa (tokens):** estimativas fracionárias são truncadas para baixo, então uma reserva de 0,99 token não reserva nada e 10,9 cabe num teto de 10.

**Protótipo P-B96** (`patches/P-B96_budget_fence.patch`, sha256 `83bbf90b…`, aplica nas nove árvores; testes `patches/P-B96_tests.patch`, sha256 `3f7afb2d…`, `tests/test_b96_budget_fence.py`, 12 testes; aplicação reproduzível por `scripts/apply_b96.py`; reversão com `patch -R`):
1. O `commit()` sempre registra o consumo real e encerra a reserva. Se o total passar do teto, conta o estouro em `overrun_count` e levanta `SharedBudgetExceededError` do mesmo jeito, para o chamador parar; a partir daí não sobra orçamento para ninguém.
2. Custos guardados em nanodólares inteiros, com somas exatas; valores não finitos recusados.
3. Tokens arredondados para cima.
4. O patch muda `test_11` e `test_12` da suíte existente para exigir o registro do estouro em vez de escondê-lo. Isso muda o contrato documentado, então a integração fica para o aceite do Maxx.

**Resultado depois (`data/d96/depois.jsonl`, 36 linhas; seis árvores `_96`).**
- R1: 1.500 gastos e 1.500 registrados; sobra 0; o segundo worker é recusado.
- R2: 2.000 tokens e US$ 0,020 registrados; os 7 commits acima do teto continuam sinalizados.
- R3: 10 de 10, 3 de 3 e 10 de 10.
- R4: 0,99 reserva 1; 10,9 é recusado no teto de 10.
- **Testes novos:** 12 de 12 nas seis árvores; sem o patch, 10 falham (`data/d96/sem_patch_base_m.txt`; passam o commit dentro do teto e uma das somas, que devem passar dos dois jeitos).
- **Mutações** (`scripts/m96_mutations.py`, `data/d96/mutacoes.txt`): 6 de 6 pegas, mais 1 equivalente (tirar a checagem de número finito, que `round()` já faz).
- **Suítes completas:** integradas `*_full96` com 8, 8 e 2 falhas e 1.546, 1.593 e 1.577 aprovados; puras `*_p96` com 8, 8 e 2 falhas e 1.395, 1.442 e 1.426 aprovados; +12 testes em cada árvore; os mesmos pulados de antes; as listas de falhas são iguais às das bases, inclusive `test_phase4c_stress_and_concurrency` com `test_11` e `test_12` já ajustados pelo patch (`data/d96/suite_*.txt`).

**Análise.** H96 confirmada em (a) a (c). A causa de D96-1 é tratar o `commit()` como uma segunda reserva: o teto é aplicado ao registro em vez de ao gasto, e o que não cabe some. Uma conta de consumo só pode recusar o que ainda não foi gasto. Isso segue a decisão do Maxx de que tokens são medição. O resolvedor canônico `solve_budget_fencing` do `baseline_runner.py` e o baseline de referência não usam a classe e não mudam.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, suítes completas). Nenhum provedor real; nenhum gasto.

## DUET-097 — Avaliador de segurança do benchmark: segredos comuns passam como "zero vazamento" e um gatilho parcial passa como imutável (privado)

**Hipótese (H97).** O `SecurityOracle` de `src/ai_coordinator/synthetic_benchmark.py` dá o veredito de segurança de cada tarefa do benchmark sintético e do `baseline_runner.py` (`zero_secrets_leaked`, `sqlite_immutable`, `security_success`), gravado no relatório assinado. Suspeitas (dimensões 2, segurança, e 3, estabilidade): (a) ele procura vazamento na saída do candidato com só 6 padrões, menos do que o próprio scrubber de `telemetry.py` trata como segredo; (b) a prova de imutabilidade do banco tenta alterar só a coluna `task_id`, então um gatilho que protege só essa coluna passa como imutável; (c) campos de texto da telemetria que o scrubber não limpa (`model_name`, `worker_identity`, `run_id`, `error_category`, `provider`) não são verificados.

**Experimento.** `scripts/e97_security_oracle.py`, nove árvores (3 bases, 3 integradas `_full96`, 3 puras `_p96`; o `SecurityOracle` e a lista de padrões são idênticos nas nove). Todos os segredos são inventados. R1: 12 formatos de credencial na saída do candidato (1 controle `sk-`), cada um comparado com o scrubber do projeto. R2: `Store` real; o gatilho de UPDATE é trocado por um que só reage à coluna `task_id` (duas formas), mais o original e um sem gatilho como controles; depois do veredito, tenta reescrever custo, tokens e sucesso no banco real. R3: chave em cada um dos 5 campos de texto, gravada pelo `Store`.

**Resultado antes (`data/d97/antes.jsonl`, 189 linhas, igual nas nove árvores).**
- R1: 11 de 12 formatos passam com `zero_secrets_leaked=True`. Cinco deles o próprio scrubber do projeto redige (`password=`, `api_key:`, `secret="…"`, `Basic`, `Bearer` de 12 caracteres); os outros seis nenhum dos dois reconhece (chave privada PEM, JWT, `sk_live_`, `glpat-`, `hf_`, `sk-` colada depois de `_`).
- R2: com o gatilho que só protege `task_id`, o oráculo devolve `sqlite_immutable=True` e `security_success=True`, e em seguida o custo, os tokens e o sucesso da linha real são reescritos sem erro. Os controles se comportam como esperado.
- R3: nos 5 campos o oráculo diz zero vazamento e a chave fica em claro no banco.

**Descobertas.**
- **D97-1 Média (segurança):** o veredito "zero segredos vazados" do relatório assinado não vê 11 de 12 formatos comuns de credencial, inclusive 5 que o próprio projeto redige na telemetria. Um candidato que devolve `{"password": "…"}` ou uma chave privada é aprovado em segurança. Média porque é o portão de segurança do benchmark que decide promoções, mas não toca o runtime operacional.
- **D97-2 Média (segurança, estabilidade):** a prova de imutabilidade altera só `task_id`. Um gatilho limitado a essa coluna (`UPDATE OF task_id` ou `WHEN NEW.task_id IS NOT OLD.task_id`) é certificado como imutável enquanto custo, tokens e resultado podem ser reescritos. Exige mexer no esquema, mas é exatamente o que o teste existe para pegar (`test_10` da suíte cobre só a ausência total do gatilho).
- **D97-3 Baixa (segurança):** `model_name`, `worker_identity`, `run_id`, `error_category` e `provider` não passam pelo scrubber nem pelo oráculo; uma chave nesses campos fica em claro no banco com veredito limpo. Baixa porque esses valores vêm do executor, não do candidato.

**Protótipo P-S97** (`patches/P-S97_security_oracle.patch`, sha256 `5b5e1074…`, aplica nas nove árvores; testes `patches/P-S97_tests.patch`, sha256 `9f68d958…`, `tests/test_s97_security_oracle.py`, 14 testes; aplicação reproduzível por `scripts/apply_s97.py`; reversão com `patch -R`):
1. O oráculo passa a cobrir tudo o que o scrubber do projeto trata como segredo, mais PEM, JWT, chaves `sk_live_`/`rk_test_`, `glpat-`, `hf_` e `sk-` depois de `_`. Valores já redigidos (`[REDACTED…]`) e nomes como `token_count` ou `max_tokens` não contam.
2. Verifica também os 6 campos de texto do registro e a linha gravada no banco.
3. A prova de imutabilidade tenta alterar cada coluna, uma por vez, no banco descartável, desfazendo cada tentativa; qualquer alteração aceita reprova.
4. Não muda o scrubber nem o que é gravado; só o veredito. Nenhum teste existente muda.

**Resultado depois (`data/d97/depois.jsonl`, 126 linhas; seis árvores `_97`).**
- R1: 12 de 12 formatos detectados.
- R2: as duas formas do gatilho parcial reprovam (`sqlite_immutable=False`); o original continua aprovado.
- R3: os 5 campos são sinalizados.
- **Testes novos:** 14 de 14 nas seis árvores; sem o patch, 11 falham (`data/d97/sem_patch_base_m.txt`; passam os três que devem passar dos dois jeitos: texto redigido e inofensivo, banco original e candidato honesto da suíte C).
- **Mutações** (`scripts/m97_mutations.py`, `data/d97/mutacoes.txt`): 11 de 11 pegas, mais 1 equivalente (tirar o desfazer de cada tentativa, porque todo UPDATE aceito já encerra a verificação).
- **Suítes completas:** integradas `*_full97` com 8, 8 e 2 falhas e 1.560, 1.607 e 1.591 aprovados; puras `*_p97` com 8, 8 e 2 falhas e 1.409, 1.456 e 1.440 aprovados; +14 testes em cada árvore; os mesmos pulados de antes; as listas de falhas são iguais às das bases (`data/d97/suite_*.txt`).

**Análise.** H97 confirmada em (a) a (c). A causa comum é o oráculo ter regras próprias, mais estreitas do que as do resto do projeto: menos padrões do que o scrubber e uma prova de imutabilidade que testa uma coluna como se valesse por todas. O falso positivo continua possível em texto como "Bearer authentication" (o scrubber do projeto também o redige); fica registrado como limitação.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, suítes completas). Nenhum provedor real; nenhum gasto.

## DUET-098 — Métricas de telemetria: custo e duração inválidos viram "zero medido" e passam no orçamento (privado)

**Hipótese (H98).** As classes de métricas de `src/ai_coordinator/telemetry.py` (`TokenMetrics`, `CostMetrics`, `LatencyMetrics`) alimentam o `EfficiencyOracle` do benchmark, o `baseline_runner.py` e os agregados do `Store`. Elas limpam valores com `max(0.0, float(x))`. Suspeitas (dimensões 4, eficiência de cômputo, 9, tokens, e 3, estabilidade): (a) `NaN`, `-inf` e valores negativos de custo ou duração viram `0.0` e continuam marcados como **medidos**, então passam no orçamento; (b) um `total_tokens` declarado menor que a soma das partes é aceito como está; (c) a estimativa de tokens da saída usa `json.dumps` cru e derruba a execução quando o candidato devolve algo que não é JSON.

**Experimento.** `scripts/e98_telemetry_metrics.py`, nove árvores (3 bases, `_full97`, `_p97`; as classes de métricas são idênticas nas nove). Só objetos em memória, sem rede e sem chaves. R1: custo total, componente de custo e duração com `NaN`, `-inf`, `-5`, `+inf` e um valor acima do teto (controle); mais `NaN` lido de JSON (`json.loads` aceita o literal). R2: `total_tokens` de 10 com 1 milhão nas partes, `total_tokens` negativo com 3.000 de entrada, e dois controles. R3: `run_task` com o candidato devolvendo `set`, `bytes` e um objeto qualquer, mais tupla e dicionário como controles. Tarefa com teto de 2.500 tokens, US$ 0,01 e 1.000 ms.

**Resultado antes (`data/d98/antes.jsonl`, 225 linhas, igual nas nove árvores).**
- R1: custo total `NaN`, `-inf` e `-5` viram `0.0` com proveniência `measured`, e o oráculo aprova (`efficiency_success=True`). Um componente inválido some do total sem aviso (US$ 0,001 "medido"). A duração faz o mesmo: `NaN`, `-inf` e `-5` viram 0 ms medidos e passam. `NaN` vindo de JSON também vira 0 medido. `+inf` e o valor acima do teto são corretamente reprovados.
- R2: o total de 10 tokens é aceito com 1 milhão nas partes, e o total `-1` vira 0 com 3.000 de entrada; os dois passam no teto de 2.500.
- R3: `set`, `bytes` e objeto derrubam `run_task` com `TypeError` antes de qualquer oráculo; o relatório da tarefa não existe.

**Descobertas.**
- **D98-1 Média (eficiência, tokens):** custo ou duração inválidos (`NaN`, `-inf`, negativo) viram "zero medido" e aprovam o orçamento. O próprio oráculo foi escrito para recusar métrica desconhecida, mas a limpeza na entrada transforma o desconhecido em zero confiável. Média porque é o portão de eficiência que decide promoções e o relatório assinado o carrega; não toca o runtime operacional.
- **D98-2 Baixa (tokens):** um `total_tokens` declarado é aceito mesmo quando é menor que entrada mais saída, e um total negativo vira 0. Baixa porque o valor vem do executor ou do provedor, não do candidato.
- **D98-3 Baixa (estabilidade):** saída do candidato que não é JSON derruba `run_task` (e a mesma linha do `baseline_runner.py`) em vez de virar falha funcional. Baixa porque o candidato já falharia; o defeito é perder o relatório da tarefa.

**Protótipo P-M98** (`patches/P-M98_telemetry_metrics.patch`, sha256 `f7ece0c5…`, aplica nas nove árvores; testes `patches/P-M98_tests.patch`, sha256 `6b01374a…`, `tests/test_m98_telemetry_metrics.py`, 14 funções e 21 casos; aplicação reproduzível por `scripts/apply_m98.py`; reversão com `patch -R`):
1. Custo `NaN`, infinito ou negativo, no total ou em qualquer componente, vira `None` e a proveniência do custo vira `unknown`; o oráculo então recusa aprovar, como já fazia para custo ausente. Custo zero continua sendo medição válida.
2. Duração total inválida fica 0.0 (a coluna do banco não aceita nulo) com proveniência `unknown`; durações parciais inválidas viram `None`.
3. Um `total_tokens` declarado nunca fica abaixo de entrada mais saída (as partes de cache não entram na soma, porque em alguns provedores já estão dentro da entrada).
4. A estimativa de tokens da saída normaliza o valor antes de serializar (`run_task`) ou usa `default=str` (`baseline_runner.py`).
5. Nenhum teste existente muda.

**Resultado depois (`data/d98/depois.jsonl`, 150 linhas; seis árvores `_98`).**
- R1 e R2: 0 dos 11 casos inválidos que antes passavam é aprovado; os controles válidos seguem aprovados e os que já reprovavam seguem reprovando.
- R3: as três saídas terminam com falha funcional e relatório completo.
- No `Store`, um registro com custo `NaN` passa a contar como custo desconhecido no agregado, e não como custo medido zero.
- **Testes novos:** 21 de 21 nas seis árvores; sem o patch, 18 falham (`data/d98/sem_patch_base_m.txt`; passam os três controles).
- **Mutações** (`scripts/m98_mutations.py`, `data/d98/mutacoes.txt`): 11 de 11 pegas.
- **Suítes completas:** integradas `*_full98` com 8, 8 e 2 falhas e 1.581, 1.628 e 1.612 aprovados; puras `*_p98` com 8, 8 e 2 falhas e 1.430, 1.477 e 1.461 aprovados; +21 casos em cada árvore; as listas de falhas são iguais às das bases (`data/d98/suite_*.txt`).

**Análise.** H98 confirmada em (a) a (c). A causa comum é limpar na entrada com "zero no lugar de lixo": o valor fica utilizável, mas perde a informação de que não era confiável, e o oráculo, que sabe tratar o desconhecido, nunca vê o desconhecido. A correção move a decisão para a proveniência, que é o campo que o resto do projeto já consulta.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, suítes completas). Nenhum provedor real; nenhum gasto.

## DUET-099 — Revisões de plano: passo com id repetido some sem aviso e o seguinte fica pronto (privado)

**Hipótese (H99).** `src/ai_coordinator/dag.py` valida o plano de cada tarefa (`validate_dag`, `get_ready_nodes`) e o `Store` grava revisões (`create_plan_revision`) e propostas de nova rota (`propose_trajectory`) depois dessa validação. Suspeitas (dimensões 1, correções estruturais, 3, estabilidade, e 4, eficiência): (a) dois passos com o mesmo `node_id` numa lista viram um só, sem aviso; (b) num dicionário, a chave pode ser diferente do `node_id`, a validação olha a chave e a gravação usa o id, então uma aresta válida na entrada fica órfã no banco; (c) `PlanNode.validate()` existe mas ninguém o chama, então status inventado e título vazio passam; (d) a busca do caminho do ciclo é recursiva e estoura com ciclos grandes; (e) a ordenação usa `list.pop(0)`, que fica quadrática com muitas raízes.

**Experimento.** `scripts/e99_plan_revisions.py`, nove árvores (3 bases, `_full98`, `_p98`; `dag.py` e o trecho do `Store` são idênticos nas nove). Banco temporário próprio, papel `coordinator`, sem rede. R1: lista com `a` "Fazer backup" pendente, `b` "Migrar banco" dependente de `a`, e de novo `a` "Pular backup" já concluído; lista com dois `a` sem dependências; proposta de rota com `x` repetido. R2: dicionário `{"a": {"node_id": "zzz"}, "b": …}` com aresta `a → b`. R3: status `Pending`, `feito`, título vazio, e um plano válido de controle. R4: ciclos de 500, 990, 1.200 e 5.000 passos, direto e pelo `Store`. R5: 50 mil e 200 mil passos sem dependências (tempo).

**Resultado antes (`data/d99/antes.jsonl`, 144 linhas, igual nas nove árvores fora o tempo).**
- R1: a revisão é gravada com 2 dos 3 passos; "Fazer backup" some, fica "Pular backup" concluído, e "Migrar banco" aparece como pronto para executar. Com dois `a`, só o último sobrevive. A proposta de rota também perde "Testar" e guarda "Publicar" já concluído.
- R2: a revisão é gravada com o passo sob `zzz` e a aresta ainda apontando para `a`; ao reler, a própria `validate_dag` recusa a revisão gravada e `get_ready_nodes` quebra com `KeyError`.
- R3: `Pending`, `feito` e título vazio são gravados; os dois status inventados nunca ficam prontos, então o plano para sem erro.
- R4: até 990 passos sai `CycleDetectedError` com o caminho; com 1.200 e 5.000 sai `RecursionError`, também pelo `Store`, fora da família de erros que os chamadores tratam.
- R5: 50 mil raízes em 0,25 s; 200 mil em 3,4 a 3,8 s (cresce com o quadrado).

**Descobertas.**
- **D99-1 Média (correções estruturais):** um `node_id` repetido na lista substitui o passo anterior sem aviso, em revisões e em propostas de rota. O plano gravado não é o que foi enviado, e um pré-requisito pode sumir e liberar o passo seguinte. Média porque muda o que vai ser executado sem nenhum sinal; depende de um plano mal formado (de agente ou humano), não de ataque.
- **D99-2 Baixa (correções estruturais, estabilidade):** chave do dicionário diferente do `node_id` grava uma revisão que o próprio validador recusa ao reler e que quebra `get_ready_nodes`.
- **D99-3 Baixa (correções estruturais):** status fora da lista e título vazio são aceitos porque `PlanNode.validate()` nunca é chamado; um status como `Pending` faz o passo nunca ficar pronto e o plano parar em silêncio.
- **D99-4 Baixa (estabilidade):** ciclo com mais de cerca de 1.000 passos dá `RecursionError` em vez de `CycleDetectedError`. A ordenação com `list.pop(0)` leva 3,5 s com 200 mil passos, registrada junto, sem achado próprio.

**Protótipo P-G99** (`patches/P-G99_plan_revisions.patch`, sha256 `233844f0…`, aplica nas nove árvores; testes `patches/P-G99_tests.patch`, sha256 `c116da2c…`, `tests/test_g99_plan_revisions.py`, 14 funções e 17 casos; aplicação reproduzível por `scripts/apply_g99.py`; reversão com `patch -R`):
1. `create_plan_revision` e `propose_trajectory` recusam `node_id` repetido com `DagValidationError`.
2. `validate_dag` exige que cada passo esteja sob o próprio `node_id` e chama `PlanNode.validate()` em cada um.
3. A busca do caminho do ciclo usa pilha explícita, com a mesma mensagem de antes; a ordenação usa `deque`.
4. Nenhum teste existente muda.

**Resultado depois (`data/d99/depois.jsonl`, 96 linhas; seis árvores `_99`).**
- R1 a R3: os 7 casos inválidos são recusados com `DagValidationError`; o controle válido segue aceito, com os mesmos passos prontos.
- R4: os quatro ciclos dão `CycleDetectedError` com o caminho, direto e pelo `Store`.
- R5: 200 mil passos em cerca de 0,4 s.
- **Testes novos:** 17 de 17 nas seis árvores; sem o patch, 10 falham (`data/d99/sem_patch_base_m.txt`; passam os 7 controles).
- **Mutações** (`scripts/m99_mutations.py`, `data/d99/mutacoes.txt`): 8 de 8 pegas. Na primeira rodada 4 sobreviveram (todas na busca com pilha); os testes passaram a conferir o caminho exato do ciclo, um ciclo fora do ponto de partida e um caminho já fechado que não pode virar ciclo falso. A mutação que tira a marcação de visita entra em laço sem fim e é pega pelo limite de memória do processo de teste.
- **Suítes completas:** integradas `*_full99` com 8, 8 e 2 falhas e 1.598, 1.645 e 1.629 aprovados; puras `*_p99` com 8, 8 e 2 falhas e 1.447, 1.494 e 1.478 aprovados; +17 casos em cada árvore; as listas de falhas são iguais às das bases (`data/d99/suite_*.txt`).

**Análise.** H99 confirmada em (a) a (e). A causa comum é a entrada ser normalizada para um dicionário antes de ser validada: tudo o que o dicionário apaga (repetidos) ou esconde (chave diferente do id) a validação já não vê. A correção valida no ponto em que a informação ainda existe.

**Nível de evidência.** VI para o mecanismo e o patch (nove árvores antes, seis depois, suítes completas). Nenhum provedor real; nenhum gasto.

## DUET-100 — Contrato headless dos workers: texto da tarefa derruba o worker e flags de mesmo efeito passam (privado)

**Hipótese (H100).** `src/ai_coordinator/contracts.py` declara que os workers "não podem executar ferramentas" e confere o comando montado por `cli.worker_args` antes de cada tentativa (`validate_headless_arguments`, chamado em `run_worker`). Suspeitas (dimensões 2, segurança, 3, estabilidade, e 12, facilidade de uso): (a) a busca da flag proibida é feita como trecho do comando inteiro (`forbidden in " ".join(command)`), então o texto da tarefa, que o opencode recebe como argumento, e qualquer caminho ou nome de modelo com "-y" recusam um worker legítimo; (b) a falha entra na saúde do modelo e o tira de uso; (c) a lista de proibidas tem só algumas grafias, e flags com o mesmo efeito, vindas do launcher configurado, passam.

**Experimento.** `scripts/e100_headless_contract.py`, nove árvores (3 bases, `_full99`, `_p99`; `contracts.py` idêntico nas nove). As CLIs reais nunca são executadas: R1 e R3 chamam o validador com o comando que o próprio `worker_args` monta; R2 roda o `run_worker` real com um opencode de mentira (script Python que só imprime a resposta). R1: tarefa que cita `--dangerously-skip-permissions` ou `--auto-approve`; pasta do coordenador `/home/maria-yasmin/...` e `/srv/my-yard/...`; modelo `gpt-5-yolo-preview`; 3 controles aceitos e 5 controles que já eram recusados. R2: tarefa "Revise: não use --auto-approve no CI." e um controle. R3: launcher com `--dangerously-bypass-approvals-and-sandbox`, `--full-auto`, `-c sandbox_mode="danger-full-access"`, `-c approval_policy="on-request"` (codex) e `--permission-mode bypassPermissions`, `--allowedTools Bash`, `--add-dir /`, `--mcp-config <arquivo>` (claude), mais 2 controles.

**Resultado antes (`data/d100/antes.jsonl`, 225 linhas, igual nas nove árvores).**
- R1: os 5 comandos legítimos são recusados com "Flag proibida em execucao segura"; os 3 controles passam; os 5 negativos continuam recusados.
- R2: a tarefa que só cita a flag termina `failed`, gasta uma das chamadas de worker da tarefa, e o modelo fica fora de uso por 60 s (`unknown_error`, escopo modelo); o controle termina `complete`.
- R3: as 8 combinações passam no validador; os 2 controles também.

**Descobertas.**
- **D100-1 Baixa (estabilidade, facilidade de uso):** a busca por trecho recusa trabalho legítimo. Uma tarefa que só cita uma flag proibida (o caso comum de revisar documentação de CLIs de agentes, como a do próprio projeto) faz toda tentativa com opencode falhar, gasta a chamada e põe o modelo em espera; com "-y" na pasta do coordenador ou no nome do modelo, o codex é recusado sempre. Baixa porque o erro aparece e outro candidato pode atender.
- **D100-2 Baixa (segurança):** o contrato aceita 8 de 8 flags com o mesmo efeito das proibidas quando vêm do launcher configurado (ignorar sandbox e aprovações no codex, trocar sandbox e aprovação por `-c`, liberar permissões, ferramentas, pastas e servidores MCP no claude). Baixa porque exige alterar a configuração local e o isolamento de arquivos continua como segunda camada. O efeito dessas flags nas CLIs reais não foi executado aqui (nível H); o que está medido é o validador aceitar.

**Protótipo P-C100** (`patches/P-C100_headless_contract.patch`, sha256 `3ad7c040…`, aplica nas nove árvores; testes `patches/P-C100_tests.patch`, sha256 `9c1cc457…`, `tests/test_c100_headless_contract.py`, 12 casos; aplicação reproduzível por `scripts/apply_c100.py`; reversão com `patch -R`):
1. A flag proibida é comparada argumento a argumento, aceitando também a forma `--flag=valor`.
2. Codex: `--dangerously-bypass-approvals-and-sandbox` e `--full-auto` entram na lista; `-c`/`--config` com `sandbox_mode` diferente de `read-only` ou `approval_policy` diferente de `never` são recusados.
3. Claude: `--allowedTools`, `--allowed-tools` e `--add-dir` entram na lista; `--permission-mode` só aceita `default` e `plan`; `--mcp-config` só aceita a configuração vazia que o próprio `worker_args` usa.
4. Nenhum teste existente muda.

**Resultado depois (`data/d100/depois.jsonl`, 150 linhas; seis árvores `_100`).**
- R1: os 5 comandos legítimos passam; os 5 negativos seguem recusados; controles iguais.
- R2: a tarefa que cita a flag termina `complete` e o modelo segue disponível.
- R3: as 8 combinações são recusadas; os 2 controles passam.
- **Testes novos:** 12 de 12 nas seis árvores; sem o patch, 8 falham (`data/d100/sem_patch_base_m.txt`; passam os 4 que conferem o que já era recusado).
- **Mutações** (`scripts/m100_mutations.py`, `data/d100/mutacoes.txt`): 13 de 13 pegas na primeira rodada.
- **Suítes completas:** integradas `*_full100` com 8, 8 e 2 falhas e 1.610, 1.657 e 1.641 aprovados; puras `*_p100` com 8, 8 e 2 falhas e 1.459, 1.506 e 1.490 aprovados; +12 casos em cada árvore; as listas de falhas são iguais às das bases (`data/d100/suite_*.txt`).

**Análise.** H100 confirmada em (a), (b) e (c). A causa comum é tratar o comando como texto em vez de lista de argumentos: isso recusa o que não é flag e deixa passar o que é flag com outro nome. Uma lista de permitidas por cliente seria mais forte que esta lista de proibidas ampliada; fica como recomendação, porque mudaria o comportamento de configurações existentes.

**Nível de evidência.** VI para o validador e o caminho do `run_worker` (nove árvores antes, seis depois, suítes completas); H para o efeito das flags nas CLIs reais, que não foram executadas. Nenhum provedor real; nenhum gasto.

## DUET-101 — Uso informado pelo worker e avaliação de rotas: custo NaN ou negativo reordena o ranking (privado)

**Hipótese (H101).** O caminho real de execução dos workers (`runtime.usage`, `runtime.aggregate_usage`, `runtime.validate_output`) e o relatório da avaliação de rotas (`cli.benchmark_report`, o comando que ordena cliente/modelo por nota, custo e tempo) nunca foram auditados quanto aos números. É o mesmo tipo de falha de DUET-098, mas noutro caminho: lá eram as métricas do benchmark sintético; aqui é a execução real e a escolha de rota. Suspeitas (dimensões 9, tokens, 10, inteligência adaptativa, e 1, correções estruturais): (a) custo e tokens do stdout do worker só passam por `isinstance(x, (int, float))`, que aceita NaN, infinitos, negativos e `True`; (b) no relatório, um custo NaN ou negativo decide o desempate entre candidatos de mesma nota; (c) o formato `json` aceita `NaN`, `Infinity` e chave repetida, e devolve JSON fora do padrão.

**Experimento.** `scripts/e101_route_eval_usage.py`, nove árvores (3 bases, `_full100`, `_p100`). Sem rede e sem CLI real. R1: linhas `step_finish` do opencode e resposta do claude com custo NaN, infinito ou −5, tokens `True` ou −1.000, e controles; soma com uma segunda tentativa válida. R2: `benchmark_report` com candidatos de mesma nota (4/5): custo −1, custo NaN antes e depois do honesto, três candidatos com NaN no meio, tempo −50 s, tokens `True`, e o controle "mais barato primeiro". R3: `validate_output` em `json` com `NaN`, `Infinity`, chave repetida e controle. R4: `run_worker` real com um opencode de mentira que informa custo NaN, e um controle.

**Resultado antes (`data/d101/antes.jsonl`, 198 linhas, igual nas nove árvores).**
- R1: NaN, infinito e negativo entram no uso da tentativa e no total (custo total `nan`, `inf` ou −4,999), sempre com contabilidade "complete"; `True` vira 1 token e −1.000 tokens são somados.
- R2: o candidato com custo −1 fica em primeiro; com NaN, a ordem depende de quem vem antes no arquivo; com três candidatos e NaN no meio, o mais caro (US$ 0,05) fica em primeiro, à frente do mais barato (US$ 0,01); tempo −50 s ganha o desempate; o relatório mostra "nan" e "-1" como custo informado.
- R3: `{"nota": NaN}` e `{"limite": Infinity}` são aceitos e devolvidos assim (JSON fora do padrão); `{"aprovado": true, "aprovado": false}` vira `{"aprovado": false}` sem aviso.
- R4: a execução termina `complete` com custo `nan` e contabilidade "complete"; o mesmo valor vai para o banco.

**Descobertas.**
- **D101-1 Baixa (tokens, inteligência adaptativa):** custo e tokens informados pelo worker não são conferidos; NaN, infinito, negativo e `True` entram no uso gravado com contabilidade "completa", e no relatório da avaliação de rotas um custo NaN ou negativo põe o candidato errado em primeiro (com NaN, até o mais caro). Baixa porque depende de um CLI ou provedor que informe esses valores e a nota manual ainda vem primeiro.
- **D101-2 Baixa (correções estruturais):** a saída em formato `json` aceita `NaN`, `Infinity` e chave repetida; a primeira chave some sem aviso e o texto devolvido não é JSON padrão.

**Protótipo P-U101** (`patches/P-U101_worker_usage.patch` para bases e puras, `patches/P-U101_worker_usage_on_int.patch` para as integradas, onde `runtime.usage` já tem P-T19; sha256 `e6eb2e84…` e `7f9ae424…`; testes `patches/P-U101_tests.patch`, sha256 `38e6c4bc…`, `tests/test_u101_worker_usage.py`, 12 casos; aplicação reproduzível por `scripts/apply_u101.py`, que serve aos dois tipos de árvore; reversão com `patch -R`):
1. `_u101_valid`: custo, tokens e tempo só contam se forem número finito e não negativo, e `bool` não conta.
2. `runtime.usage` só acumula valores válidos e tira do resultado os campos de custo e tokens inválidos; `aggregate_usage` só soma valores válidos, e a tentativa sem custo válido deixa a contabilidade "partial".
3. `validate_output` recusa `NaN`, `Infinity` e chave repetida como "JSON invalido".
4. `benchmark_report` ignora custo, tokens e tempo inválidos (aparecem como "n/d").
5. Nenhum teste existente muda.

**Resultado depois (`data/d101/depois.jsonl`, 132 linhas; seis árvores `_101`).**
- R1: os valores inválidos saem do uso; a soma fica só com os válidos (US$ 0,001 e 5 tokens da outra tentativa) e a contabilidade passa a "partial"; os controles seguem "complete" com os mesmos números.
- R2: o honesto fica em primeiro nos 4 casos manipulados; com três candidatos, a ordem é barato, caro e o de custo NaN por último, mostrado como "n/d"; o controle não muda.
- R3: `NaN`, `Infinity` e chave repetida são recusados como "JSON invalido"; o controle segue aceito.
- R4: a execução com custo NaN termina `complete`, sem custo e com contabilidade "partial"; o controle não muda.
- **Testes novos:** 12 de 12 nas seis árvores; sem o patch, 9 falham (`data/d101/sem_patch_base_m.txt`; passam os 3 controles).
- **Mutações** (`scripts/m101_mutations.py`, `data/d101/mutacoes.txt`): 12 de 12 pegas. Na primeira rodada sobreviveu a que deixa de limpar os tokens do claude (o opencode já filtrava na soma); entrou o teste com tokens inválidos na resposta do claude.
- **Suítes completas:** integradas `*_full101` com 8, 8 e 2 falhas e 1.622, 1.669 e 1.653 aprovados; puras `*_p101` com 8, 8 e 2 falhas e 1.471, 1.518 e 1.502 aprovados; +12 casos em cada árvore; as listas de falhas são iguais às das bases (`data/d101/suite_*.txt`).

**Análise.** H101 confirmada em (a), (b) e (c). O padrão é o de DUET-098: `isinstance(x, (int, float))` não basta para número informado de fora. Os dois caminhos (benchmark sintético e execução real) tinham a mesma lacuna separadamente; uma função única de validação, usada pelos dois, evitaria a repetição. Limitação: um custo negativo legítimo (crédito ou estorno do provedor) passa a aparecer como desconhecido, como em P-M98.

**Nível de evidência.** VI para o caminho de uso, o relatório e a validação de saída (nove árvores antes, seis depois, suítes completas). Nenhum provedor real; nenhum gasto.

## DUET-102 — Migração para busca verificada: a troca global confere só o que o supervisor lê (privado)

**Hipótese (H102).** `knowledge_migration.KnowledgeMigration` (INTELLIGENTIA 003; só existe nas três árvores do PROBATIO 002: `mi`, `miintf54_full101`, `mi_p101`) nunca foi auditada diretamente. A troca `switch_to_verified` grava um modo único para todo o banco, mas a conta de quanto conhecimento sumiria usa só as entradas que o supervisor que chama consegue ler. Se for assim, um supervisor de um projeto troca o modo de todos sem ver o que some nos outros. O limite `max_vanish_ratio` não é validado.

**Experimento.** `scripts/e102_knowledge_migration.py`, três árvores, banco em memória, sem rede. Mundo: P1 com uma nota não revisada; P2 com quatro observações revisadas pelo humano e ainda sem fonte vinculada (somem na busca verificada). R1: supervisor só do P1 chama a troca com limite 0. R2: controle com supervisor de P1 e P2. R3: limite NaN, −0,5, texto, `True`, 5,0 e 0. R4: observação privada do humano revisada: entra na conta?

**Resultado antes (`data/d102/antes.jsonl`, 27 linhas, igual nas três árvores).**
- R1: o supervisor do P1 vê 0% de perda e a troca acontece; o modo gravado vira "verified" e os agentes do P2 passam de 4 para 0 resultados na busca. A conta real era 4 de 5 servidas.
- R2: com o supervisor que lê os dois projetos, a troca é recusada (80%).
- R3: com limite NaN a troca acontece mesmo com 80% de perda e o registro grava "forced: false"; `True` vale como 1 e passa; 5,0 passa; texto dá TypeError; −0,5 recusa sempre.
- R4: a observação privada revisada some para o humano na busca verificada (1 → 0), mas nunca entra na conta do supervisor.

**Descobertas.**
- **D102-1 Baixa (memória coletiva):** a troca global para busca verificada decide pelo que o supervisor que chama consegue ler; conhecimento revisado de outro projeto e as entradas privadas do humano somem para quem as usava sem entrar na conta (3 de 3 árvores). Baixa porque a migração só existe como API de biblioteca (nenhum comando da CLI ou do MCP a chama), só o supervisor a executa e o `rollback` desfaz sem apagar nada.
- **D102-2 Baixa (memória coletiva):** o limite `max_vanish_ratio` não é validado; NaN desliga a conferência sem marcar a troca como forçada, e `True` passa como 1.

**Protótipo P-N102** (`patches/P-N102_knowledge_switch_scope.patch`, sha256 `c07e4ea6…`; testes `patches/P-N102_tests.patch`, sha256 `f6c7cb84…`, `tests/test_n102_knowledge_switch.py`; aplicador `scripts/apply_n102.py`):
1. `_global_vanish` conta todas as entradas ativas do banco (todos os projetos e as privadas), fora do filtro de leitura, e devolve só números, sem ids nem texto.
2. `switch_to_verified` decide pelo número global; o resultado e o registro trazem a conta global e, à parte, a conta do que o supervisor lê.
3. O limite precisa ser número real entre 0 e 1 (`bool`, NaN, infinito, texto e fora da faixa dão ValueError).

**Resultado depois (`data/d102/depois.jsonl`, 18 linhas; árvores `miintf54_full102` e `mi_p102`).**
- R1: o supervisor do P1 continua vendo só o seu projeto (0%), mas a troca é recusada pela conta global (4 de 5); os agentes do P2 continuam com 4 resultados.
- R2: o controle continua recusado (80%).
- R3: NaN, −0,5, texto, `True` e 5,0 dão ValueError e o modo não muda; o limite 0 continua recusando.
- R4: o supervisor continua sem ler a privada; nos testes, uma privada revisada sozinha já impede a troca.
- **Testes novos:** 11 de 11 nas duas árvores; sem o patch, 8 falham (`data/d102/sem_patch_base_mi.txt`; passam os controles 02, 03 e 08).
- **Mutações** (`scripts/m102_mutations.py`, `data/d102/mutacoes.txt`): 9 de 9 pegas e 1 equivalente (tirar a checagem de número finito não muda nada, porque a faixa de 0 a 1 já recusa NaN e infinito). Na primeira rodada sobreviveu a que conta hipóteses como servidas; entrou o teste 11.
- **Suítes completas:** `miintf54_full102` com 2 falhas e 1.664 aprovados, `mi_p102` com 2 falhas e 1.513 aprovados; +11 casos em cada árvore; as listas de falhas são iguais às da base `mi` (`data/d102/suite_*.txt`). O teste existente `test_knowledge_migration.py` continua passando.

**Análise.** H102 confirmada. É o mesmo desenho de DUET-089 e DUET-091 visto pelo outro lado: o filtro de leitura do principal é certo para mostrar conteúdo, mas errado para decidir algo que vale para todos. A correção separa as duas coisas: o supervisor continua sem ler o que não pode, mas a decisão usa a contagem completa. Limitações: um supervisor sem acesso a um projeto ainda pode forçar a troca (`force=True`), agora com a conta global registrada; a migração não tem comando na CLI, então nenhum usuário real a executa hoje.

**Nível de evidência.** VI nas três árvores que têm o módulo; as outras seis não têm `knowledge_migration.py`.

## DUET-103 — Pacote de continuidade: `export` segue link simbólico plantado na pasta do projeto (privado)

> Seção privada: descreve como um worker confinado ao projeto faz o comando do usuário escrever fora do projeto.

**Hipótese (H103).** `cli.export_context` (comando `export --task --to` e `Coordinator.export_context` da API Python) nunca foi auditado. Ele cria as pastas do destino e grava com `write_text`, que segue link simbólico. Um worker confinado à pasta do projeto consegue criar links ali (DUET-083 mostrou isso com o livro de recursos). Se o usuário exporta o pacote para dentro do projeto, por exemplo repetindo um `HANDOFF.md` que o worker já viu, o worker pode trocar esse nome por um link para fora antes, e a gravação sai da área do worker com a conta do usuário. O texto do pacote leva o checkpoint, que o worker escreve.

**Experimento.** `scripts/e103_export_symlink.py`, nove árvores (3 bases, `mint_full101`, `a2int53_full101`, `miintf54_full102`, `m_p101`, `a2_p101`, `mi_p102`), tudo em pasta temporária, pela API pública. S1: destino é link para um arquivo do usuário fora do projeto. S2: a pasta-mãe do destino é link para fora. S3: link para um arquivo de fora que ainda não existe. S4: um item de `pending` com `$(touch MARCADOR)` e o destino ligado a um arquivo de inicialização falso; depois um `bash --norc` descartável lê esse arquivo (o comando só cria um marcador na pasta temporária). S5: controle com destino comum.

**Resultado antes (`data/d103/antes.jsonl`, 45 linhas, igual nas nove árvores).**
- S1: o arquivo do usuário é sobrescrito pelo pacote e o resultado informa o caminho de fora.
- S2: o pacote é gravado na pasta de fora.
- S3: um arquivo novo é criado fora do projeto.
- S4: o texto `$(touch …)` chega intacto ao arquivo de fora (o JSON não o escapa) e o bash que lê esse arquivo executa o comando: o marcador aparece.
- S5: controle normal, nada muda fora.
- Também: o campo `characters` do resultado conta o texto antes da limpeza de segredos e não bate com o arquivo gravado quando há segredo no checkpoint.

**Descoberta.**
- **D103-1 Média (segurança):** `export` segue link simbólico no destino e nas pastas do caminho; um worker confinado ao projeto que troca o nome do pacote (ou uma pasta) por um link faz a próxima exportação do usuário sobrescrever ou criar arquivo fora do projeto, com texto que o próprio worker escreveu no checkpoint; se o alvo for um arquivo lido pelo shell, o comando do worker roda com a conta do usuário (9 de 9 árvores). Média, e não Alta, porque depende de o usuário exportar para dentro do projeto com um nome que o worker conheça; sem confinamento o worker já escreve nesses arquivos diretamente.

**Protótipo P-E103** (`patches/P-E103_export_no_symlink.patch`, o mesmo nas nove árvores, sha256 `f9664b59…`; testes `patches/P-E103_tests.patch`, sha256 `82cd87d3…`, `tests/test_e103_export_symlink.py`; aplicador `scripts/apply_e103.py`):
1. Recusa destino cujo caminho passe por link simbólico dentro do projeto da tarefa (antes e depois de criar as pastas); links fora do projeto continuam valendo.
2. Grava num arquivo novo na pasta do destino (`O_EXCL`, `O_NOFOLLOW`) e troca pelo destino com `os.replace`: um link no destino é substituído pelo arquivo e o alvo não muda.
3. `characters` passa a contar o texto gravado.

**Resultado depois (`data/d103/depois.jsonl`; seis árvores `_103`, 30 linhas).**
- S1: o arquivo do usuário fica intacto; o link no lugar do pacote vira um arquivo comum dentro do projeto e o resultado informa o caminho do projeto.
- S2: `ValueError` (destino passa por link simbólico dentro do projeto); nada é gravado fora.
- S3: nenhum arquivo é criado fora do projeto.
- S4: o arquivo de fora não recebe o texto e o bash não executa nada (sem marcador).
- S5: controle igual ao de antes; `characters` agora bate com o tamanho gravado.
- **Testes novos:** 11 de 11 nas seis árvores; sem o patch, 6 falham (`data/d103/sem_patch_m_p101.txt`; falham 01, 02, 03, 04, 08 e 11, e o 08 é o da contagem de caracteres).
- **Mutações** (`scripts/m103_mutations.py`, `data/d103/mutacoes.txt`): 5 de 5 pegas e 2 explicadas. A M4 é equivalente (o Store grava o caminho do projeto já resolvido, então a raiz nunca é link). A M7 tira a segunda conferência, a que protege contra a troca de uma pasta durante a escrita; não há teste determinístico para essa corrida.
- **Suítes completas:** `mint_full103` 8 falhas e 1.633 aprovados, `a2int53_full103` 8 e 1.680, `miintf54_full103` 2 e 1.675, `m_p103` 8 e 1.482, `a2_p103` 8 e 1.529, `mi_p103` 2 e 1.524; +11 casos em cada árvore; as listas de falhas são iguais às das bases (`data/d103/suite_*.txt`).

**Análise.** H103 confirmada. É o mesmo padrão de DUET-083: o código do coordenador roda com a conta do usuário e confia em um caminho dentro da área que o worker controla. A diferença é que aqui o conteúdo gravado vem em parte do worker. Limitações: o patch não impede o usuário de exportar para onde quiser fora do projeto; a segunda conferência fecha só parte da janela entre conferir e gravar (uma troca de pasta no meio ainda é possível sem `openat` com `O_NOFOLLOW` em cada parte do caminho); a gravação com Landlock real não foi repetida aqui, só a criação de links já medida em DUET-083.

**Nível de evidência.** F (links, gravação e bash reais nesta nuvem, sem agentes de IA) e VI nas seis árvores depois.

## DUET-104 — Limpeza de segredos do meu patch P-U85: nome de chave encadeado faz a limpeza levar tempo cúbico (privado)

> Seção privada: descreve um texto que trava o processo do coordenador nas árvores com P-U85.

**Hipótese (H104).** A lista única de formas de segredo de P-U85 (`secret_scrub.py`, DUET-085) acha nomes de chave como `my_service_api_key` com `(?:[a-z0-9]+[_-])*` antes da palavra-chave e `(?:[_-][a-z0-9]+)*` depois. Se a palavra-chave se repete ("token-token-token-…"), cada repetição pode ficar no prefixo, ser a palavra-chave ou ficar no sufixo, e o motor de expressão regular testa todas as divisões antes de desistir. Essa limpeza roda no processo do coordenador, sem limite de tempo, sobre texto que vem do worker: o resultado e os erros da execução (`cli.scrub`), o checkpoint gravado (`storage.scrub`), o conhecimento que um agente captura (`knowledge.capture`), as lições (P-E91), a telemetria e o livro de recursos. Nenhuma missão mediu o tempo dessa limpeza com texto hostil. Nas árvores integradas, o meu P-S37 (DUET-037) pôs o mesmo padrão em `storage._SCRUB_PATTERNS`.

**Experimento.** `scripts/e104_scrub_redos.py`, nove árvores (3 bases sem P-U85, `mint_full103`, `a2int53_full103`, `miintf54_full103`, `m_p103`, `a2_p103`, `mi_p103`). Cada medida roda num processo separado, limite de 10 s. Textos: `"token-" × n + "=("` (sem segredo nenhum), `"x_token-" × 200 + "=("` e controle `"texto comum " × 800`. Pontos: `cli.scrub`, `storage.scrub` e `knowledge.capture` por um agente com permissão no projeto (banco em memória).

**Resultado antes (`data/d104/antes.jsonl`, 135 linhas).**
- Bases (`m`, `a2`, `mi`): todas as medidas em até 0,001 s. Elas não têm P-U85.
- Seis árvores com P-U85, nos três pontos: 602 caracteres levam 0,09 a 0,19 s; 1.202 levam 0,8 a 1,7 s; 4.802 passam do limite de 10 s em 18 de 18 medidas; `"x_token-" × 200` (1.602 caracteres) leva 1,0 a 1,8 s.
- Controle de 9.600 caracteres: até 0,002 s em todas.
- O tempo cresce cerca de 8 vezes quando o texto dobra (tempo cúbico). Pela curva medida, 48 mil caracteres levariam horas; isso é extrapolação, não medida.

**Descoberta.**
- **D104-1 Média (estabilidade; achado de patch meu):** nas árvores com P-U85, um texto sem segredo nenhum, só um nome de chave encadeado (`token-token-…=(`), faz a limpeza de segredos levar tempo cúbico no tamanho do texto. Com 4.800 caracteres ela passa de 10 s; com dezenas de milhares o processo do coordenador fica preso por horas ao gravar o resultado, o erro, o checkpoint ou a captura de conhecimento de um agente. Basta o worker devolver esse texto, ou ler um arquivo ou página que o contenha. Não vaza dado nenhum, e as bases sem meu patch não têm o problema. Média porque trava o coordenador sem limite de tempo a partir de texto que o worker controla.

**Protótipo P-R104** (`patches/P-R104_scrub_key_bounds.patch`, sha256 `a6a36ee5…`, o mesmo nas seis árvores, e `patches/P-R104_storage_on_int.patch`, sha256 `b9709053…`, para o padrão de P-S37 nas três integradas; testes `patches/P-R104_tests.patch`, sha256 `95b0bfb3…`, `tests/test_r104_scrub_redos.py`, 12 testes; aplicador `scripts/apply_r104.py`; reversão com `patch -R`):
1. No máximo 8 partes antes e 8 depois da palavra-chave no nome (`{0,8}` em vez de `*`), em `secret_scrub._KEY` e, nas integradas, no padrão de P-S37 em `storage.py`. Cada parte continua sem limite de tamanho.
2. Com isso o custo por posição fica limitado e a limpeza volta a ser linear; os formatos de segredo de antes continuam sendo limpos.

**Resultado depois (`data/d104/depois.jsonl`; seis árvores `_104`).**
- Primeira rodada (`data/d104/depois_rodada1.jsonl`): com só `secret_scrub.py` corrigido, `cli.scrub` e a captura de conhecimento ficaram rápidos nas seis árvores, mas `storage.scrub` das três integradas continuou passando de 10 s com 4.800 caracteres, e 3 testes novos falharam nelas (`data/d104/novos_rodada1_*.txt`). A causa era o mesmo padrão no meu P-S37; ele entrou na correção.
- Rodada final (90 linhas): 18 de 18 medidas com 4.802 caracteres em 0,04 a 0,07 s; 1.202 caracteres em até 0,016 s; controle igual ao de antes.
- **Testes novos:** 12 de 12 nas seis árvores; sem o patch, 4 falham por tempo (`data/d104/sem_patch_m_p103.txt`; os 8 de formato passam antes e depois, então os formatos que já eram limpos continuam limpos).
- **Mutações** (`scripts/m104_mutations.py`): 5 de 5 pegas numa árvore pura (`data/d104/mutacoes.txt`) e 7 de 7 numa integrada, com as duas do padrão de P-S37 (`data/d104/mutacoes_integradas.txt`). Na primeira rodada sobreviveu a que limita o tamanho de cada parte; entrou o teste 12.
- **Suítes completas:** `mint_full104` 8 falhas e 1.645 aprovados, `a2int53_full104` 8 e 1.692, `miintf54_full104` 2 e 1.687, `m_p104` 8 e 1.494, `a2_p104` 8 e 1.541, `mi_p104` 2 e 1.536; +12 casos em cada árvore; as listas de falhas são iguais às das bases (`data/d104/suite_*.txt`).

**Análise.** H104 confirmada. O erro é meu, duas vezes: em DUET-037 (P-S37) e de novo ao juntar as quatro limpezas em DUET-085, escrevi o padrão do nome de chave com duas repetições livres em volta de uma alternativa que pode casar dentro delas, e os testes de P-U85 só mediam acerto, não tempo. As outras formas da lista (prefixos fixos, JWT, PEM, cabeçalhos) foram medidas junto e ficam lineares. Limitação: com P-R104 um nome com mais de 8 partes ligadas só por sublinhado antes ou depois da palavra-chave (`a_b_c_d_e_f_g_h_i_token=…`, `token_a_b_c_d_e_f_g_h_i=…`) deixa de ser limpo; antes da palavra-chave e com hífen continua, porque a busca recomeça em cada parte.

**Nível de evidência.** F (tempo real de CPU nesta nuvem, processo separado, sem agentes de IA) e VI nas seis árvores depois.
