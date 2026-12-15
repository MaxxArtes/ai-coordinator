# STATUS · DISTRIBUTIO 001

- Estado: concluída (DUET-001 → DONE na fila).
- Base: 89f3b4f (alpha.2). Ramo: research/cloud/distributio-001.
- Comprovado: reivindicação atômica + lease + fencing + idempotência (E1 simulado; P1 e P2 físicos).
- Parcial: ganho de agendamento vem da ordem por prazo; previsão acrescenta pouco.
- Negativo: Issues sem CAS, partição estática, fallback para FIFO, eventos sem reconciliação.
- Pendente: homologar na alpha.3 local, Windows e macOS; decisão do Maxx sobre adotar envelope assinado e fila local.
