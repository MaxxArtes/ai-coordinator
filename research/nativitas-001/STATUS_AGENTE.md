# STATUS · NATIVITAS 001
- Estado: concluída (DUET-005 → DONE).
- Base: 89f3b4f (alpha.2). Ramo: research/cloud/nativitas-001.
- Comprovado (Linux, medição física): serviço persistente + cliente nativo reduz o hook de 26–30 ms para 1,7–1,8 ms e, com Git, de 65–73 ms (3 processos) para 2,5–6,3 ms (~1 processo); decisões idênticas ao observador real; cota nunca excedida com kill -9; falha fechado; memória estável.
- Negativo: serviço com cliente Python (−13% a −22%); cache Git só por HEAD/index (51 de 900 respostas erradas).
- Pendente: tudo no Windows.
