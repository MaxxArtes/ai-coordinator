# Plano de integração alpha.3/Windows (SYNTHESIS 001)

Propostas para revisão humana. Nada aqui autoriza mudança em `main`, runtime, MCP ou percentuais oficiais. Toda integração entra por branch de candidata, com revisão humana quando a incerteza passar de 20%.

## P1 Correções de segurança comprovadas
- **O quê:** patches da CORRECTIO (NEW-01 replay no ledger, DEF-16/17 conexão SQLite por thread, corrida na inicialização do MCP) e checagem do emissor em `open_session` (AUCTORITAS).
- **Depende de:** D1 (alpha.3), D3 (código MCP RC4 para o emissor).
- **Aceite:** reproduzir na alpha.3 o ataque de replay (0 aceitos), o teste de queda do interpretador (0/6), a corrida do MCP (0 falhas); chamada de `open_session` com emissor forjado recusada no servidor. Suíte completa sem regressão.
- **Rollback:** reverter o commit do patch; nenhum esquema muda.

## P2 Núcleo de distribuição
- **O quê:** reivindicação atômica (`BEGIN IMMEDIATE` + `UPDATE … RETURNING`), lease, token de fencing, chave idempotente no destino, outbox.
- **Depende de:** D1.
- **Aceite:** repetir DISTRIBUTIO 002 na alpha.3 com crash real nos 4 pontos, kill -9 e partição: 0 duplicatas, 0 escrita velha aceita, 0 tarefa perdida. Controle sem idempotência precisa duplicar (prova que o teste detecta).
- **Rollback:** fila nova atrás de flag; voltar a flag mantém a fila antiga intacta.

## P3 Contrato de compatibilidade fail-closed
- **O quê:** matriz como dado versionado; capacidade declarada ignorada; versão não testada vale 0; fencing, deduplicação, sequência e validação por mensagem.
- **Depende de:** D1.
- **Aceite:** os quatro braços de ablação da COMPATIBILITAS reproduzidos como testes de integração; `2.1.399` e `2.x` recusados.
- **Rollback:** a matriz é só dado; versão anterior do arquivo restaura o comportamento.

## P4 Windows nativo
- **O quê:** serviço de hook com named pipe e ACL, `CREATE_NO_WINDOW`, cliente nativo (NATIVITAS); contenção de processos e shells (CONTINUUM); medição de contenção de CPU (GOVERNANTIA).
- **Depende de:** D4.
- **Aceite:** portões da CONTINUUM (zero liberação prematura, zero autoridade simultânea, zero propagação indevida de aprovação, zero alteração fora da raiz de teste); hook abaixo de 5 ms p95 com respostas iguais ao observador real; nenhuma janela de console aparecendo.
- **Rollback:** desinstalar o serviço; o hook volta ao caminho Python atual.

## P5 Sessão O5
- **O quê:** identificador opaco com vínculo e prova de posse; ocioso 120 min, absoluto 12 h.
- **Depende de:** D3.
- **Aceite:** corpus de ataques da SESSIONIS reproduzido contra o MCP real; TOTP e tokens fora de logs, memória textual e GitHub.
- **Rollback:** voltar ao modo de sessão atual por configuração; sessões O5 abertas expiram.

## P6 Memória verificada e contexto sob orçamento
- **O quê:** patches 0001+0002 da INTELLIGENTIA (migração com plano, portão e rollback para legacy) e empacotamento de contexto com memória presa ao hash da faixa.
- **Depende de:** D1 e medição de tokens com modelo real.
- **Aceite:** 0 respostas erradas servidas no conjunto da INTELLIGENTIA 004 rodado na alpha.3; ganho de tokens medido, não estimado.
- **Rollback:** `AI_COORDINATOR_KNOWLEDGE_TRUST=legacy`.

## P7 Agendamento
- **O quê:** EDF 0,5 + trava de CPU + calibração por projeto + defesa de prazo.
- **Depende de:** P4 (CPU medida).
- **Aceite:** em modo sombra, decisões registradas lado a lado com a ordem atual por pelo menos uma semana de uso; menos prazos perdidos e 0 estouros de orçamento.
- **Rollback:** desligar o modo; a ordem atual nunca deixa de rodar.

## Não integrar
- Issues como fila; cache Git por HEAD/index; mapa completo de símbolos sempre carregado; envelhecimento extra para tarefas grandes; ritmo de gasto; ordenação por previsão sem fallback seguro.
