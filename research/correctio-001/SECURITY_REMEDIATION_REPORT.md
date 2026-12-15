# Remediação de segurança (NEW-01, NEW-02)

## NEW-01 · replay de autorização equivalente
Assinatura e aprovação cobrem `authorization_id.strip()`; o ledger usava o valor cru. A mesma assinatura com espaços, tab, quebra de linha ou espaço ideográfico registrava outro orçamento, sem chave de assinatura.
- alpha.2: 8 de 9 variantes aceitas, também depois de reabrir o banco e com 16 threads.
- Três estratégias testadas (rejeição por regex, normalização, identidade canônica): todas bloqueiam. Escolhida a mais simples e verificável: id cru ≠ id canônico é recusado, mais índice único em `canonical_sha256`.
- Abertura de ledger antigo com duplicata já gravada: o patch recusa iniciar (`LedgerCorruptionError`). Precisa de ferramenta de quarentena antes de ir para produção (CP-004).
- Rollback para a alpha.2 depois da migração: o índice fica no banco e continua bloqueando o replay.
- **Comprovada experimentalmente** na alpha.2. Se a alpha.3 mudou o ledger, reproduzir lá antes de declarar resolvido.

## NEW-02 · ReDoS no ToolBroker
`regex=True` rodava o padrão do chamador com `re`, que não libera o GIL nem tem prazo; `timeout_seconds=10` é declarado e nunca usado.
- `(a+)+$` em 24 caracteres: processo inteiro parado 1,09 s, ×4 a cada 2 caracteres. Ampliar lista de padrões proibidos não resolve (variantes equivalentes infinitas).
- Motor limitado `regex` com prazo cumulativo de 2 s: prazo respeitado, lacuna de heartbeat 5 ms. Sem a biblioteca, `regex=True` falha fechado e a busca literal continua.
- **Comprovada experimentalmente**; depende de aprovar `regex` como dependência opcional e incluí-la na distribuição offline.
