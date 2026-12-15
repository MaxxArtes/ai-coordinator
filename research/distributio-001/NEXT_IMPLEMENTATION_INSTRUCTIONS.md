# DISTRIBUTIO 001 · próximas instruções de implementação

Nada abaixo foi aplicado ao produto. Cada item precisa de autorização do Maxx e de homologação na alpha.3 local (Windows/macOS) antes de entrar.

1. **Fila local atômica como fonte de verdade.** Tabela SQLite WAL com `state`, `holder`, `token` (monotônico), `lease_until`. Reivindicar com `BEGIN IMMEDIATE` + `UPDATE … RETURNING`; concluir com `WHERE id=? AND token=?`. Critério: 0 duplicatas em P1 com 8 processos e kill -9 (já reproduzido aqui).
2. **GitHub só como transporte.** O arquivo `coordination/DUET_TASKS.md` continua sendo a caixa de entrada; escrever com push sem `--force` (CAS por ref), um commit por mudança de estado, reler e ceder em caso de recusa. Não usar a fila do GitHub como prova de autorização.
3. **Envelope assinado.** Cada tarefa carrega `task_id, project, issuer, recipient, capabilities, chain, revision, issued_at, ttl_s, idem_key, payload, uncertainty` + assinatura Ed25519 do emissor; ampliação de escopo exige aprovação humana assinada. Reaproveitar `crypto_signatures.py`/truststore da fase 4C em vez de chave nova. Protótipo: `scripts/e3_envelope.py`.
4. **Efeitos externos.** Ligar o token e a chave idempotente ao Resource Ledger (`record_intent` → `confirm_applied`, `reconcile_resources` antes de retry, `prepare_compensation` para o que passou antes do cancelamento). Não prometer exactly-once.
5. **Ordem de despacho.** Prazo com envelhecimento como padrão; previsão de velocidade só como desempate. Fallback determinístico para EDF (não para FIFO) quando o erro médio das últimas 10 previsões passar de 20%, com pedido de revisão humana. Medir espera máxima para conter starvation.
6. **Comunicação.** Se um dia houver eventos (webhook), manter uma consulta de reconciliação; sem eventos, o intervalo atual (hora em hora, 08–22h) dá p95 de ~61 min. Mudar frequência real é decisão do Maxx.
7. **Rollback.** Tudo atrás de uma flag desligada por padrão; desligar volta ao fluxo atual sem migração destrutiva (tabela nova, nada removido).

Testes mínimos antes de integrar: crash/lease/trabalhador antigo, ACK perdido, cancelamento fora de ordem, conflito de escrita, partição (fila local inacessível pela nuvem), replay e ciclo de delegação.
