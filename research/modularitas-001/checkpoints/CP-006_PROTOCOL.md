# CP-006 · Protocolo (M20–M22)

Base CP-005 99ea997. Fontes inalteradas. Alpha.3 indisponível.

- M20. Consulta × reconciliação na alpha.2. Tarefa com checkpoint e reserva abandonada. API resume e um protótipo somente leitura que reaproveita Store.task e Store.runs (SQLite mode=ro, query_only, sem Store.__init__), três vezes cada, com digest do conteúdo de todas as tabelas e da árvore de arquivos. Disputa: outro processo segura BEGIN IMMEDIATE por 3 s. Armazenamento somente leitura: bind mount remontado ro em namespace de usuário, com controle de escrita que precisa falhar. Reconciliação: CLI resume duas vezes.
- M21. 82 testes do próprio Core (7 arquivos) em Python 3.11, 3.12, 3.13 e 3.14.5 relocável. pytest puro do host é sobreposto por links onde falta; nada é baixado.
- M22. Cutover com coleta de resíduos (CUTOVER_GC=1): SIGKILL em cada um dos 7 passos, duas vezes, e nova tentativa. Controle: resíduo estranho com release ativa 0.6.1.

Aceites: consulta sem alteração; reconciliação idempotente na segunda chamada; zero resíduos e current íntegro após nova tentativa.
