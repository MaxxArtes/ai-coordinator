# Índice de experimentos

| ID | Atividade | Efeito |
|---|---|---|
| C01-HOOK-01 | CPython frio/persistente e CRC em Python/C; referência C fria/quente/lote | Medido em Linux. Reproduzir com `timeout 90s python3 experiments/benchmark_hooks.py`. |
| C05-REC-01 | Continuidade com efeitos sintéticos, reservations e receipts | 21 quedas abruptas e efeitos únicos, CP-002. |
| C07-FIX-01 | Model Fingerprint offline | 240 controles offline, CP-003. |
| C01-HOOK-02 | Rust e Go frio, residente e lote, comparados com Python | 126 ensaios, CP-004 |
| C01-HOOK-03 | Carga quente com uma ou duas réplicas por linguagem | 72 ensaios, CP-004 |
| C02-IPC-01 | Telemetria, IPC e persistência | 18 trajetórias, CP-003 |
| C03-C04-SCHED-01/02 | VRAM residente e deadlining em holdout | 304 trajetórias sintéticas, CP-003 |
| C05-REC-02 | Reconciliação em modo somente leitura | 4 testes novos, CP-004 |
| C06-GATE-01 | Encerramento separado do lançador e descendente | 12 fixtures Linux, CP-004 |
| C09-DRIFT-01 | Abstenção e janela de aprendizado, com gate fixo | 512 trajetórias sintéticas, `experiments/drift.py` |

| WPS‑01 | `experiments/approval_storm.py` | 32 sementes × 4 cenários × 5 políticas sintéticas | [protocolo e resultado](reports/PROCESS_STORM_ANALYSIS.md) |
| WPS‑02 | `experiments/approval_fairness.py` | 48 sementes × 4 cargas × 6 políticas sintéticas | [protocolo e resultado](reports/APPROVAL_FAIRNESS.md) |
