# Registro de testes de mutação

Cada teste roda em três estados: alpha.2 sem patch, com patch, e com a proteção removida (mutante). Um teste só vale se falhar no primeiro e no terceiro.

| Teste | Proteção removida | Sem patch | Com patch | Mutante |
|---|---|---|---|---|
| test_correctio_new01_replay.py (5) | Índice único | 4 falham | 5 passam | 1 falha |
| idem | Checagem do id canônico | | | 1 falha (manifesto reassinado) |
| idem | Ambas | | | 4 falham |
| test_correctio_new02_redos.py (3) | `timeout=` do `regex` | morto aos 12 s | 3 passam (3,1 s) | falha |
| test_correctio_new03_checkpoint.py (3) | Monotonia do espelho | 3 falham | 3 passam | 1 falha |
| idem | Espelho fora do commit | | | 1 falha |
| idem | Nova tentativa | | | 1 falha |
| test_correctio_def03_tree.py | Detecção de grupo só de zumbis | falha | passa | falha |
| test_correctio_def17_shared_connection.py (2) | Trava no guarda | 2 falham (queda) | 2 passam | 2 falham |
| test_correctio_new04_batcher.py (4) | Despertar no primeiro registro | n/a (protótipo) | 4 passam | teste esparso falha |
| idem | Críticos fora da fila | | | teste de saída abrupta falha |
| test_correctio_new05_search_equivalence.py (2) | Guarda de U+FFFD | n/a | 2 passam | falha |
| idem | Pré-filtro sempre ligado | | | falha |
| test_correctio_mcp_runtime_race.py (1) | Trava de inicialização | falha | passa | falha |

Nota: a primeira mutação de NEW-05 por `sed` não aplicou (U+FFFD literal no arquivo) e foi refeita com substituição exata. DEF-06 e o portão de identidade têm laboratório, mas ainda não têm teste com mutação.
