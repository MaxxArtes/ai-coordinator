# Descobertas

- **C01-HOOK-01.** A fronteira quente de Python com binascii e C teve p95 semelhante neste protocolo. Inicialização e vida útil explicam parte grande da diferença de tempo de ciclo. Medir hooks reais antes de migrar linguagem. Lote de oito amortiza round trips, mas nesta carga aumentou o p95 individual.
- **C05-REC-01.** A confirmação perdida não obriga a repetir o efeito quando o destino dispõe de recibo idempotente consultável. Outbox e destino podem ter bancos independentes. A autorização precisa ser validada no destino ou o supervisor deve provar o encerramento completo antes do handoff.
