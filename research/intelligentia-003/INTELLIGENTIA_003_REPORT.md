# INTELLIGENTIA 003 — migração da memória verificada, tamanho de tarefa e tokens reais

Data: 2026-12-15. Branch `research/cloud/intelligentia-003`. Nada da `main`, do runtime operacional, da candidata
auditada ou dos percentuais oficiais foi alterado. Código de produto só como patch (`patches/0002-…`).

## Resumo

| Frente | Resultado | Estado |
|---|---|---|
| Migração para conhecimento verificado | patch `0002` sobre `0001`: modo persistido, plano → aplicar → portão → rollback, controle de acesso, invalidação | **comprovado** na candidata pós-CORRECTIO montada aqui: 0 regressões (1307 ok / mesmas 3 falhas antigas), 18 testes, 14/15 mutantes |
| Lentidão das observações | consulta de contradições em lote | **comprovado**: 4,9x → 1,07x com 5 mil; 9,05x → 0,92x com 20 mil |
| Tamanho de tarefa | declarado, estimado e desconhecido comparados | **comprovado em simulação**: fallback 8 sempre seguro; declaração não precisa ser obrigatória |
| Tokens reais | harness e protocolo prontos | **não medido**: esta sessão não usa a sua assinatura e não vê a cota da VERITAS 002 |

## 1. Memória coletiva
Decisão aplicada: verificado vira o padrão **depois** da migração; observações, hipóteses e não comprovados ficam
em `find_observations` / `find(trust=investigation)`, só por pedido explícito, cada item com `epistemic_status`,
`trusted`, número de autores independentes e valor rejeitado anterior.

- **Chamadores:** os dois que existiam já pedem `investigation` pelo `0001`. `find_operational_precedents` era uma
  porta lateral que servia fato "verificado" sem checar a fonte; agora respeita o vínculo. Um teste de AST falha se
  surgir chamador novo de `find`/`find_operational_precedents` sem `trust=` explícito.
- **Registros anteriores:** banco escrito pela alpha.2 pura abre e migra (teste com subprocesso na alpha.2).
  Antes de migrar o modo padrão continua `investigation`: mesmo resultado de hoje, só com rótulos.
- **Migração:** inventário (o que sumiria no modo verificado) → plano com digest (decisões aceitas ganham vínculo
  com o próprio conteúdo; fatos do Oracle com evidência e sha registrado ganham vínculo com esse sha; o resto fica
  "precisa de fonte") → aplicar em uma transação, recusando plano velho → troca só se a fração que sumiria ficar
  abaixo do limite (padrão 0) ou com `force`.
- **Invalidação:** reverter não ressuscita fato invalidado; revincular fonte invalidada é recusado.
- **Acesso:** só supervisor muda o modo e escreve no log; o log é append-only por gatilho; consulta de contradição
  não lê outros projetos.
- **Rollback:** `AI_COORDINATOR_KNOWLEDGE_TRUST=legacy` (sem tocar no banco) ou `rollback(to="legacy")`. Rollback
  para `verified` é recusado. Os vínculos ficam, então voltar a verificado depois não repete o trabalho.
- **Desempenho:** ver CP-002. A sobrecarga vinha de uma consulta por registro com o índice errado.

## 2. Agendamento adaptativo
Tabela completa no CP-002. Conclusão: declarar tamanho é opcional. Política recomendada: declarado quando existe e
o solicitante tem histórico confiável; senão estimativa por categoria quando há amostras; senão fallback 8. Nunca
usar fallback "grande". O tamanho só decide o resgate de tarefa viável perto do prazo, então errar a estimativa
custa entregas, não segurança: 0 violações em todas as variantes.

## 3. Tokens reais
Nenhum token real foi medido. A CLI desta sessão usa o acesso da plataforma, não a sua assinatura, e não consigo
confirmar que a VERITAS 002 não precisa da cota agora. Números de bytes desta campanha e das anteriores **não** são
redução de tokens.

Preparado: `harness/token_harness.py` (nativo, Coordinator atual com mapa completo, recuperação seletiva, caminho
rápido), `components` para o custo fixo real de mapa, prefixo, ferramentas, memória e ponte, travas de cota e
`harness/PROTOCOL.md` com o passo a passo no Windows.

## O que ainda precisa ser homologado
- alpha.3: não existe no remoto; tudo aqui foi sobre alpha.2 + CORRECTIO.
- Windows e macOS: a suíte e os experimentos rodaram só em Linux.
- Tokens reais: rodar a bateria localmente depois da VERITAS 002.
- Dependência opcional `regex`: a falha antiga de busca regex continua porque não instalei pacote listado pelo
  projeto sem o seu sim.

## Decisões suas
1. Rodar a bateria de tokens localmente quando a VERITAS 002 liberar (≈46 chamadas com Sonnet).
2. Limite do portão de troca para verificado: 0% de itens que somem (padrão) ou outro valor.
3. Adotar a hierarquia validada de tamanho (declarado → estimado → 8) como padrão do Coordinator.
4. Instalar o `regex` opcional na homologação, para fechar a falha antiga de busca.
