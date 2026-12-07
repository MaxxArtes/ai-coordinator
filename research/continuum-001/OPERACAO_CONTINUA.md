# Operação e publicação

Recuperar o último HEAD confirmado e STATUS_AGENTE, verificar os hashes e selecionar uma hipótese do backlog. Conservar os artefatos originais. Publicar checkpoints por descoberta ou aproximadamente a cada 20 minutos de execução efetiva na branch autorizada. Verificar a revisão remota depois de cada publicação. Preservar resultados negativos, limitações, origem e separação entre laboratório e produto.

O ciclo é executado enquanto houver sessão ativa. O serviço de automações não oferece cadência inferior a uma hora. Não há execução em segundo plano confirmada para esta pesquisa. Benchmarks em processos sob timeout pertencem à sessão, e o GitHub serve como persistência de retomada. Nenhum agendamento ou workflow foi criado para simular continuidade.
