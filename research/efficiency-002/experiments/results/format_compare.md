| Resultado | JSON com envelope do Broker | JSON só resultado | Compacto | Redução compacto vs envelope |
|---|---:|---:|---:|---:|
| search 3 patterns | 531 B (~132 tok) | 429 B | 329 B (~82 tok) | 38% |
| outline ledger.py | 5261 B (~1315 tok) | 5159 B | 2019 B (~504 tok) | 62% |
| full file ledger.py (native Read-like) | 8112 B (~2028 tok) | 8112 B | 8112 B (~2028 tok) | 0% |
| read_batch 2 ranges | 1209 B (~302 tok) | 968 B | 824 B (~206 tok) | 32% |
