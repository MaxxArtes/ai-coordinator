# Próximos passos · DISTRIBUTIO

1. Exigir de todo destino externo: chave idempotente, consulta por chave, cerca por token e lápide de compensação. Sem isso, efeito duplo com trabalhador particionado (controle: 2 por semente).
2. Não integrar a reconciliação da 002: usar o comportamento de `Queue3.reconcile` (destino fora da transação).
3. Decidir no produto se `apply_compensation_step` de EXTERNAL deve exigir prova do destino. O patch `external_reconcile` faz isso por fora, atrás de bandeira desligada.
4. Repetir P1/P3 no Windows e na alpha.3 quando existir, com o `Store` completo.
5. Forçar a corrida "efeito tardio após cancelamento" fisicamente (atrasos dirigidos no proxy) para medir a lápide fora do teste unitário.
6. Replicação/failover da própria fila continua fora do escopo.
