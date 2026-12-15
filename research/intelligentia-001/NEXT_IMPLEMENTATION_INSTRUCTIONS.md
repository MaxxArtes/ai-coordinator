# INTELLIGENTIA 001 — instruções para a próxima implementação

Sugestões verificáveis localmente, em ordem de impacto. Nada aqui foi aplicado em `src/`. Cada item diz como conferir.

## Memória coletiva (núcleo `UnifiedKnowledgeCore`)
1. **Recuperação operacional só de conhecimento verificado.** Criar um modo de consulta (ou mudar o padrão de `find()` para uso por agentes) que filtre `evidence_levels` para níveis verificados (`oracle_verified`, `human_reviewed`, `validated_finding`) e devolva observações não verificadas só quando pedidas explicitamente, marcadas como hipótese.
   Conferir: rodar `experiments/e2b_governance.py`; `busca_padrao_retorna_observacao_nao_verificada_de_outro_agente` deve virar `false`.
2. **Marcar conflitos.** Quando duas entradas ativas têm valores diferentes para a mesma chave, `find()` deve devolver um conflito, não as duas versões soltas.
   Conferir: `busca_padrao_retorna_as_duas_observacoes_contraditorias` deve virar um objeto de conflito.
3. **Validade presa à fonte.** Adicionar colunas de sha/versão da fonte e de validade temporal; invalidar (não servir) quando o sha corrente difere.
   Conferir: braço NC sem sha de E2/E4 mostra o que acontece sem isso (4,4% de leitura errada; acurácia caindo 0,942 → 0,732).
4. **Quórum por principais distintos**, nunca por número de afirmações; contradição bloqueia promoção.
   Conferir: `tests/test_verified_memory.py` e o ataque de quórum de E2b (0/20 vs 20/20).
5. **Chaves com o tipo do fato** (`(kind, key)`), para não misturar classe com chamadores etc.
   Conferir: braço E_collide de E1 (0,28% de erro em L sem o tipo).
6. **Memória de erro:** guardar afirmações rejeitadas para não repetir o mesmo erro (M5 em E2).

## Tokens
7. **Cortar turnos de descoberta.** Ferramentas de recuperação carregadas de saída (sem ToolSearch nem tentativa negada). Cada requisição extra custa o prefixo inteiro (~7,7–8,5 mil tokens no dado real de EFF-002).
8. **Mapa de símbolos carregado de saída** + leitura por faixa de linhas, com janela dinâmica (janela fixa pequena gerou até 0,94 retrabalho por tarefa).
9. **Prefixo mínimo** (perfil sem ferramentas embutidas desnecessárias): foi o maior ganho isolado no dado real (−30%) e no modelo (E_min).
10. Responder sem inferência só a partir de fatos verificados e com sha corrente.
   Conferir 7–10: medir com Claude Code real os braços A/B/C/E (ver homologação no relatório). Até lá, os números são estimativas.

## Adaptação
11. **Agendador híbrido global:** usar a previsão só quando a calibração recente estiver boa (MAPE ≤ 0,20 para ligar, ≥ 0,35 para desligar) e, fora disso, voltar a prazo+idade, que não depende de previsão. Não voltar para FIFO puro.
12. **Calibração por ranking** (concordância par a par) quando as previsões puderem estar desatualizadas.
13. Não usar chave mista de folga por classe (resultado negativo).
14. **Proteção de justiça para jobs grandes** quando a política favorecer curtos (SJF baixou jobs grandes no prazo de 0,104 para 0,044 num cenário).
15. **Seleção de agentes:** ε-guloso com detector Page-Hinkley e retorno a round-robin/determinístico ao detectar mudança.
16. Manter os guardas: a adaptação não muda objetivo, permissões nem capacidade (hash de objetivo auditado); incerteza declarada >20% vai para revisão humana.
   Conferir 11–16: `experiments/e3_adaptive.py` (0 violações; IC pareado vs FIFO).
