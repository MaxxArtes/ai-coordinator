# Estabilidade e desempenho

Detalhes em `checkpoints/CP-004.md`, brutos em `raw/stability_perf_*.json` e `raw/startup__*.json`.
Perfil: frio e quente; 1 (normal), 8 (concorrência) e 32 (saturação) threads; 3 repetições; commit e caminho importado gravados.

- Erros de conexão compartilhada: presentes na alpha.2 com 8 e 32 threads; 0 com os patches.
- p99 com 1 thread: igual entre alpha.2 e patches (checkpoint ~1–1,6 ms, ponte 1,5–2,3 ms, busca 13–15 ms).
- p99 sob concorrência: ponte 106–184 ms com 8 threads, ~1,8–2,0 s com 32; busca 468–660 ms. Causa estrutural: um lock por runtime e busca presa ao GIL. O guarda de DEF-16/17 deixa a leitura concorrente ~3× mais lenta no p99 (até 52 ms).
- **p99 < 250 ms não é declarado atingido.** O perfil exato do FIRMITAS não foi encontrado.
- Startup ≤ 500 ms: comprovado. Frio 248–285 ms de mediana (máx 331 ms), quente 129–152 ms.
- Sessão longa (20 000 checkpoints): memória, descritores e threads estáveis; WAL limitado a 4,13 MB. Sem vazamento.
- Recuperação e árvores de processos: ver NEW-03 e DEF-03.
