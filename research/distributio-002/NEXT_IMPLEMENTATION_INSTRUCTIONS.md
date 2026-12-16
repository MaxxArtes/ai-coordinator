# DISTRIBUTIO 002 · próximas instruções de implementação

Nada abaixo foi aplicado ao produto. Cada passo precisa de autorização do Maxx e de homologação local (alpha.3, Windows; macOS se for alvo) antes de entrar. Tudo atrás da flag `distributed_queue` **desligada por padrão**.

## Plano de integração (ordem sugerida)

1. **Fila local como módulo novo, sem tocar o fluxo atual.** Portar `proto/dq.py` para um módulo isolado (tabelas novas `dq_inbox`, `dq_tasks`, `dq_outbox`, `dq_ledger`), com relógio monotônico para leases. Nenhuma tabela existente é alterada ou removida.
2. **Identidade.** Usar a truststore Ed25519 da fase 4C (`crypto_signatures.py`) com `key_id`, aposentadoria e revogação; aprovação humana assinada do Maxx como única forma de ampliar escopo. Revisão humana para incerteza > 20%. Fail-closed em qualquer erro.
3. **Ledger e oráculo reais.** Ligar `record_intent`/`complete` ao Resource Ledger com a chave idempotente da tarefa; `reconcile` chama `reconcile_resources` antes de qualquer nova tentativa e `prepare_compensation` para cancelados. Checar os invariantes do protótipo no Invariant Oracle a cada reconciliação. Só integrar destinos que aceitem chave idempotente ou consulta “já aplicou?”.
4. **Ordem de despacho.** EDF + envelhecimento 0,5 como padrão; guarda de starvation (espera > W) como opção configurável; não ordenar por previsão de tamanho.
5. **Transporte GitHub.** Continua só transporte. Se a fila crescer ou houver dois escritores frequentes: migrar para **um arquivo por tarefa** (0/60 conflitos em P4b) ou log com `merge=union` + número de sequência. Não usar log de acréscimo sem driver de merge (60/60 conflitos). Leitores devem ler incrementalmente (desde o último commit visto), não o arquivo inteiro.
6. **Eventos.** Se algum dia houver eventos, sempre com dedupe na inbox, número de sequência por emissor e reconciliação periódica incremental. Mudar frequência real de consulta é decisão do Maxx.

## Homologação local mínima (antes de ligar a flag)

- Rodar `tests/test_distributio002.py` e `scripts/p1_crash_run.py` no Windows da alpha.3 (trocar `os.kill(SIGKILL)` por `TerminateProcess`/`taskkill /F`), com antivírus ativo e o banco no disco local (não em pasta sincronizada). Critério: 0 violações do oráculo em 3 sementes e `integrity_check` = ok.
- Medir latência de reivindicação p50/p95/p99 no host (P1 da DISTRIBUTIO 001 deu 0,19–0,21 / 0,34–0,39 / 0,45–0,60 ms no Linux da nuvem; não presumir igual).
- Confirmar que a biblioteca `cryptography` está no empacotamento do desktop; sem ela, a flag não liga (fail-closed).

## Rollback

Desligar a flag volta ao fluxo atual (consulta horária + aprovação no Claude Duet). As tabelas novas ficam inertes e podem ser exportadas para auditoria; nenhuma migração destrutiva. Tarefas `leased` no momento do desligamento expiram e não são retomadas automaticamente; a reconciliação lista as intenções pendentes para revisão humana.
