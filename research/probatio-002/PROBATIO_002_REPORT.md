# PROBATIO 002 — consolidação das cinco dimensões e lacunas de memória e tokens (DUET-013)

Base: `main` 66b1190 (v0.6.1-alpha.53) e alpha.2 (`feature/core-evolution-001` @ 89f3b4f, 0.7.0a2).
**A alpha.3 não existe no remoto (82 refs conferidos): bloqueio registrado, nenhuma compatibilidade com alpha.3 é
declarada.** A candidata local **1b18e3c** (memória coletiva e eficiência de tokens, 32 testes, segundo o Maxx)
**não está no GitHub** (`git cat-file` não acha o objeto): não pude ler, rodar nem comparar com ela. Nada foi
promovido, nada em produção mudou, nenhuma API paga nem agente real foi usado. **Nada aqui é homologação.**

## Tipos de evidência

| Tipo | Feito aqui? |
|---|---|
| Simulação | Reaproveitada das missões anteriores (não repetida) |
| Medição física | Sim: integração dos patches nas duas bases com a suíte completa; memória verificada com processos reais do SO, SQLite compartilhado e kill -9; mutações nos testes dos patches |
| Agentes reais | Não (proibido sem autorização; tokens reais seguem sem medição) |
| Validação integrada no produto, auditoria independente, homologação | Não |

## 1. Integração física de todos os patches (P0)

Cinco patches de pesquisa aplicados juntos, em ordem, sem conflito de texto:
`A-adaptive` (ADAPTATIO 002), `D-reconcile-v2` (DISTRIBUTIO 003, corrigido aqui), `U-recover` (USABILITAS 001),
`I1-verified` (INTELLIGENTIA 002), `I2-migration` (INTELLIGENTIA 003, depende de I1).

| Árvore | Patches que aplicam | Suíte (sem os 3 arquivos de OpenRouter) |
|---|---|---|
| main 66b1190 pura | — | 1157 passaram, 2 falhas pré-existentes |
| main + 5 patches | 5/5 | **1200 passaram** (+43), as mesmas 2 falhas, 56 pulados |
| alpha.2 pura | — | 1204 passaram, as mesmas 2 falhas |
| alpha.2 + 4 patches | 4/5 (U não aplica) | **1245 passaram** (+41), as mesmas 2 falhas |

As 2 falhas são sempre as mesmas e não têm relação com os patches: bundle do desktop ausente
(`test_01_frontend_bundle_artifacts_present`) e sonda de runtime (`test_runtime_probe_isolated_from_host_pollution`).

**Correção da USABILITAS 001:** o defeito do `recover` (pid nulo) existe na main, mas **já está corrigido na
alpha.2** (`safe_process_alive` aceita `None` lá). O patch `U-recover` só vale para a linha da main e fica
redundante se a alpha.2 for integrada. Não conferi a alpha.2 antes de publicar a DUET-012; está registrado aqui.

## 2. Controles negativos por mutação (P0)

Rodei os testes de cada patch contra o código mutado (`data/mutation_controls.txt`):

- `A-adaptive`: 5 de 5 mutantes relevantes mortos (guarda de CPU, orçamento falhando aberto, orçamento
  ignorado, reserva anti-inanição, flag ligada por padrão).
- **`D-reconcile` v1 tinha um buraco:** o mutante que grava COMPENSATED **sem confirmação do destino** passava
  nos 7 testes, porque o único teste do caso usava um destino fora do ar (a exceção mascarava o defeito). Essa é
  justamente a garantia principal do patch. **Corrigido no v2** com o teste "destino silencioso" (aceita a
  chamada e não registra): o mutante agora morre. Use `D-reconcile-v2.patch`, não o v1 publicado na DISTRIBUTIO 003.
- `U-recover`: sem o patch, os 2 testes falham. `I1`: sem o código, 22 falham. `I2`: a INTELLIGENTIA 003 já
  mediu 14/15 mutantes; não repeti.

## 3. Memória verificada sob concorrência física (P1, a lacuna principal de memória)

Até aqui toda a memória verificada (INTELLIGENTIA 001–004, GOVERNANTIA-VALIDATIO) foi testada em SQLite em
memória com uma conexão, ou em simulação. Aqui: 10 processos do SO no mesmo arquivo SQLite (WAL), código da main
com I1+I2: 3 escritores honestos, 1 supervisor que verifica e vincula a versão da fonte, 1 mutador que muda as
fontes o tempo todo, 2 contaminadores e 3 leitores. 3 sementes × 8 s por braço.

| Braço | Leituras "known" | **Respostas erradas servidas** | Recusas de acesso | kill -9 | Integridade |
|---|---:|---:|---:|---:|---|
| API normal (contaminador com papel de agente) | 545 | **0** | 2.918 | 0 | ok |
| kill -9 em escritores e supervisor | 1.268 | **0** | 2.928 | 39 | ok |
| Controle: leitor legado (`find` sem verificação) | 5.385 | **2.358** | 3.148 | 0 | ok |
| Ataque: principal forjado + escrita direta no arquivo | 489 | **488** | 2.719 | 0 | ok |

Nenhum erro de trava (0 retentativas por `database is locked`), nenhuma escrita perdida contada como erro.

O que isso quer dizer:
- **Comprovado (físico, sem agentes reais):** o caminho verificado não serviu valor velho nem contaminado com
  processos concorrentes, fontes mudando e mortes abruptas. O controle mostra que o teste pega o erro quando ele existe.
- **Negativo, e é a lacuna mais séria:** `KnowledgePrincipal` é um contrato de transporte, **não autenticação**
  (o próprio código diz isso). Um processo que monta um principal "supervisor" e escreve no arquivo SQLite serve
  resposta errada em quase toda leitura. A memória só é segura se nenhum agente tiver acesso direto ao banco e
  a identidade vier de uma fronteira confiável. Os envelopes assinados (Ed25519) da DISTRIBUTIO 002 são um
  candidato para assinar escritas e vínculos da memória; não foi implementado aqui.
- Achado lateral: um supervisor (forjado ou não) pode declarar a chave tipada na entrada de outro autor antes
  dele, e a declaração do autor passa a falhar com `KnowledgeConflict`.

## 4. Lacunas de memória e tokens (checagem pedida pelo Maxx)

Fontes relidas, sem repetir pesquisa: GOVERNANTIA-VALIDATIO 001 (memória coletiva e tokens), EFFICIENCY 002,
INTELLIGENTIA 001–004.

| # | Lacuna | Estado depois desta missão |
|---|---|---|
| M1 | Memória verificada nunca testada com processos concorrentes reais | **Fechada em parte**: P1 físico acima (0 erradas; integridade ok com kill -9). Sem agentes reais. |
| M2 | Autenticidade de quem escreve e vincula (principal é dataclass) | **Aberta e confirmada pelo ataque** (488 erradas). Precisa de decisão de arquitetura. |
| M3 | Memória presa ao hash da faixa (recomendação da INTELLIGENTIA 004) | **Aberta**: só simulação; não há patch. Os patches I1/I2 prendem ao sha do arquivo. |
| M4 | Vincular digest canônico, tamanho e versão ao artefato retido; publicar associação e prova na mesma transação ou por outbox | **Aberta** no produto; outbox só existe nos protótipos da DISTRIBUTIO 002/003. |
| M5 | Revalidar autorização do leitor na entrega | Coberto em SQL na leitura (`_can_read_sql`) e pelos 2.900+ recusas medidas; entrega entre sessões (CM-03) segue só na pesquisa. |
| M6 | Eficácia real de aprendizagem e persistência entre modelos | **Aberta**: exige agentes reais. |
| M7 | Candidata 1b18e3c (memória + tokens, 32 testes) | **Não verificável**: não está no GitHub. Não sei o que ela cobre destas lacunas. |
| T1 | Tokens reais em campanha pareada e pré-registrada (mesmas tarefas, modelo, prompt, ordem) | **Aberta**. Só há QB002 n=3 (braços mediados +34%) e EFFICIENCY 002 n=2 (Haiku −30% com +21% de tempo). Tudo da INTELLIGENTIA é bytes/4. |
| T2 | Trace por chamada para decompor o custo por categoria | **Aberta**; sem ele 87% da diferença E–A fica atribuída a cache sem explicação por chamada. |
| T3 | Normalização de recibos (Anthropic/OpenAI) só em fixture | **Aberta** para dados reais. |
| T4 | Tokenizador real (`tiktoken` bloqueado no proxy) | **Aberta** neste ambiente. |
| T5 | Troca bytes × leituras extras (orçamento menor = 4 a 18× mais chamadas) | Conhecida (INTELLIGENTIA 004); nenhuma medição de custo por chamada real. |

As lacunas T1–T4 e M6 só fecham com agentes reais. Isso pede autorização explícita do Maxx (modelo, provedor,
orçamento, ou modelos gratuitos); não consumi nada.

## 5. Checklist de integração por dimensão

| Dimensão | Mecanismo | Patch | Testes do patch | Mutação | Suíte integrada | Nível |
|---|---|---|---|---|---|---|
| Inteligência adaptativa | despacho EDF+envelhecimento, guarda de CPU, calibração, reserva | A-adaptive (flag off) | 16 | 5/5 | ok nas 2 bases | pronto para revisão; só simulação de carga |
| Processamento distribuído | reconciliação e compensação externa só com confirmação do destino | D-reconcile-v2 (flag off) | 8 | 2/2 | ok nas 2 bases | pronto para revisão; usar v2 |
| Facilidade de uso | `recover` com pid nulo | U-recover | 2 | falha sem patch | ok na main | pronto para revisão só na main; redundante na alpha.2 |
| Facilidade de uso | aprovação com identidade, fachada `duet`, erros sem traceback | — | — | — | — | protótipo simulado; decisão do Maxx |
| Memória coletiva | recuperação verificada, migração, observações em lote | I1 + I2 | 22 + 18 | 22 falham sem src; 14/15 (I003) | ok nas 2 bases | pronto para revisão; concorrência física ok; **autenticidade aberta** |
| Eficiência de tokens | contexto por faixas sob orçamento | — | — | — | — | simulação (bytes/4); sem patch; sem medição real |

Critérios objetivos usados: patch aplica e reverte limpo; suíte integrada sem falha nova; cada garantia de
segurança tem teste que mata o mutante correspondente; 0 respostas erradas servidas no braço verificado e
controle negativo > 0. Taxa de aprovação: 4 de 5 patches passaram tudo de primeira; o quinto (D) passou depois
da correção do teste.

## Limitações

- Sem alpha.3, sem a candidata 1b18e3c, sem agentes reais, sem Windows ou macOS.
- O supervisor do P1 marca a evidência como verificada direto no banco (como o fixture da INTELLIGENTIA 003),
  em vez de chamar o oráculo real.
- 8 s por execução e 3 sementes por braço; volume pequeno perto de uso real de vários dias.
- O ataque com principal forjado assume acesso de escrita ao arquivo do banco, que qualquer processo local do
  mesmo usuário tem hoje.

## Rollback

Nada foi aplicado em nenhuma branch do produto. Cada patch reverte com `git apply -R <patch>` na ordem inversa
(I2, I1, U, D, A). As árvores de integração eram worktrees temporários.

## Reprodução

- Integração: `scripts/integrate.sh <worktree limpo> patches/ data/<saida>.txt`
- Concorrência: `PYTHONPATH=<src com I1+I2> python3 scripts/p1_memory_concurrency.py OUT.json <braço> <semente> 8`
- Testes: `PYTHONPATH=<src com I1+I2> python3 -m unittest discover -s tests` (3 testes, OK)
