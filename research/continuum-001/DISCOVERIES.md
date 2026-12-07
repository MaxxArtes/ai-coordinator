# Descobertas

- **C01-HOOK-01.** A fronteira quente de Python com binascii e C teve p95 semelhante neste protocolo. Inicialização e vida útil explicam parte grande da diferença de tempo de ciclo. Medir hooks reais antes de migrar linguagem. Lote de oito amortiza round trips, mas nesta carga aumentou o p95 individual.
- **C05-REC-01.** A confirmação perdida não obriga a repetir o efeito quando o destino dispõe de recibo idempotente consultável. Outbox e destino podem ter bancos independentes. A autorização precisa ser validada no destino ou o supervisor deve provar o encerramento completo antes do handoff.
- **C01-HOOK-02/03.** Go e Rust reduziram cold p95 e RSS na fixture. Sob processo persistente e carga ofertada, o p95 das três linguagens ficou próximo no braço unitário. Dois residentes reduziram cauda a 120 µs e não ajudaram uniformemente a 400 µs.
- **C05-REC-02.** A reconciliação somente leitura distingue receipt confirmado, conflito e evidência ausente. A ausência continua desconhecida, sem novo efeito ou liberação de autoridade.
- **C06-GATE-01.** O fim do lançador não prova o fim do descendente. Doze cenários Linux de transferência e encerramento identificaram os dois eventos separadamente.

- WPS‑01: deduplicação simultânea dominou a ablação sob repetição. Teto sozinho perdeu revisões legítimas em rajada heterogênea; reentrada e justiça são a hipótese seguinte.
- WPS‑02: a disciplina round-robin isolada teve efeito pequeno; a proteção das missões menores veio principalmente do teto por missão. Reentrada recuperou parte da vazão ao custo de novas tentativas e maior P95 em sobrecarga.
