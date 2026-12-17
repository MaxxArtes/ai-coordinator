# VERITAS EXTERNA 001 · checkpoints (privado; não publicar enquanto o repositório for público)

Bases: main 66b1190 (v0.6.1-alpha.53) · alpha.2 = feature/core-evolution-001 @ 89f3b4f (0.7.0a2) · candidata consolidada 2e02837/c98eb4e: ausente do GitHub (não testada).
Níveis de evidência: D documental · S simulada · F física (processos/SO reais nesta nuvem) · R execução real de agentes · I reprodução independente.

## CP-001 · 2026-12-16 22:20Z
- Tempo usado: 16 min · restante: ~13 h 40 min (fim 12:00Z = 08:00 Cuiabá)
- Frente: A (adversarial · DUET-014) concluída em primeira volta; B (memória · DUET-015) em andamento
- Hipóteses: H14.1 estado terminal pode ser reescrito (confirmada); H14.2 cancelamento não para o worker (confirmada); H14.3 replay de confirm_exit reescreve saída (confirmada); H14.4 revisão definida pelo chamador reabre CAS antigo (confirmada); H14.5 heartbeat após terminal (confirmada, baixa); H15.1 ataque de identidade forjada da PROBATIO 002 reproduz na base main+I1+I2+D-v2 (confirmada: 168/583/146 respostas erradas em 8 s por semente)
- Experimentos: a1 (6 casos × 3 árvores), b1 (300 corridas físicas × 3 árvores), mutação (7 mutantes), suítes completas (main, alpha.2, main+P-A1), m15 base (3 sementes), m15 gateway v1 (6 braços × 3 sementes)
- Testes: test_pa1_run_state 10/10 na correção; 9/10 falham em main e alpha.2 (controle negativo ok). Suítes: main 1188 ok/8 falhas, alpha.2 1235/8, main+P-A1 1194/2 (as 2 falhas são ambientais e já existiam)
- Descobertas confirmadas (nível F): ver RELATORIO §6; em main 167/300 corridas (55,7%) sobrescreveram estado terminal e 104/300 gravaram resultado depois do cancelamento confirmado; alpha.2 32/300 (10,7%) e 21/300; main+P-A1 0/300 sobrescritas, mas 5/300 ainda com arquivo de resultado gravado depois do cancelamento (corrida entre checar e gravar) → criada P-A1.1 (grava parcial, confirma, só então publica)
- Resultados negativos: P-A1 sozinha não fecha o artefato órfão; braços de controle do gateway v1 não discriminavam (oráculo bloqueava tudo) → redesenho m15b com fatos sem oráculo
- Métricas: mutação 7/7 mortos (100%); gateway v1: 0 respostas erradas em 3 sementes contra 897 na base (−100%)
- Próxima investigação: b1 v2 com P-A1.1 (4 árvores × 300), matriz m15b (8 braços × 3 sementes), custo de vazão do gateway
- Créditos/cotas: nenhuma API paga, nenhuma inferência de modelo; apenas CPU da nuvem

## Retomada
Árvores locais: /home/claude/m (main), /home/claude/a2 (alpha.2), /home/claude/pm (main+P-A1+P-A1.1, git), /home/claude/a2p (alpha.2+P-A1+P-A1.1), /home/claude/mi (main+I1+I2+D-v2 da PROBATIO 002).
Scripts em scripts/; dados brutos em data/; patches em patches/ (aplicar com git apply; reverter com git apply -R).

## CP-002 · 2026-12-16 22:25Z
- Tempo usado: 21 min · restante: ~13 h 35 min
- Frentes: A (DUET-014) concluída; B (DUET-015) concluída; A/F (DUET-016) em andamento
- Hipóteses novas: H14.7 P-A1 deixa arquivo de resultado órfão (confirmada 19/300) → P-A1.1; H15.2 gateway escritor único bloqueia identidade forjada (confirmada); H15.3 supervisor com chave roubada envenena fatos sem oráculo (confirmada 9; quorum 2 → 0); H16.1 worker assume autoridade humana removendo a variável de ambiente (confirmada 8/9); H16.2 uid separado bloqueia (confirmada 0/9); H16.3 concessão assinada reduz pedidos sem abrir ataques (confirmada em simulação)
- Experimentos acumulados: 33 execuções de m15/m15b, 1200 corridas b1v2, 4 suítes completas, e16 × 4, e16b × 3
- Testes: suítes main+P-A1+P-A1.1 1204 ok/2 falhas ambientais; alpha.2+patch 1251 ok/2
- Resultados negativos: P-A1 sozinha deixava arquivo órfão; gateway custa 27% de vazão; protótipo ~14x mais lento que escrita direta; muitas leituras "desconhecido"
- Métricas: sobrescrita terminal main 62,7% → 0%; erradas de memória 897 → 0 (fatos com oráculo) ; pedidos humanos −84%
- Próxima: DUET-017
- Créditos/cotas: nenhuma API paga, nenhuma inferência

## CP-003 · 2026-12-16 22:47Z
- Tempo usado: 43 min · restante: ~13 h 13 min
- Frentes: E (DUET-017) concluída; C (DUET-019) concluída em primeira volta; F (DUET-020) concluída em primeira volta; D (DUET-018) simulação em curso; G (DUET-021) medição física concluída em primeira volta
- Hipóteses: H17.1 reenvio cego duplica compensação (confirmada 360/360); H17.2 reconciliadores concorrentes duplicam (confirmada 12–37/120); H17.3 confirm_applied regride COMPENSATED (confirmada 360/360); H17.4 chave sem escopo confirma entre tarefas (confirmada 180); H17.5 entrega tardia deixa efeito órfão (confirmada 179); H17.6 intenção após cancelamento aceita (confirmada); H19.1 cache fora da contabilidade (confirmada, documental+execução); H19.2 codex sem uso (confirmada); H20.1 MCP sem identidade (confirmada); H20.2 6 operações reduzem contrato sem abrir ataques (confirmada, −32%, 7/7 barrados); H21.1 custo da CLI vem do import (confirmada: ~110 ms de 145 ms por comando)
- Experimentos: d17 2 variantes × 3 sementes × 11 cenários + mutação 5 mutantes; d19 6 registros × 2 bases; suíte main+P-T19; d20 3 sementes × 60 fluxos; d21 3 sementes × 30 fluxos × 5 árvores
- Testes: test_pd17 10/10; test_pt19 5/5 (4/5 falham sem patch); suíte main+P-T19 1199 ok/2 ambientais
- Resultados negativos: S1b destino desatualizado continua errando 14 (sem recibo assinado não há como); correção P-D17 custa +26% de tempo com 4 processos; universal +5–8% de latência e perde tipagem dos argumentos; Coordinator pela CLI é 6,1–6,7× mais lento que o nativo
- Créditos/cotas: nenhuma API paga, nenhuma inferência

## CP-004 · 23:03Z (19h03 Cuiabá)
- **Tempo usado:** 59 min · **restante:** ~9 h
- **Frentes:** D (DUET-018 quase completo), G (DUET-021, DUET-022), integração (DUET-023)
- **Hipóteses:** H18.1 confirmada, H18.2 confirmada, H18.3 confirmada em W6 e neutra em W5; H22 (importação responde pela maior parte do custo do CLI) confirmada
- **Experimentos nesta janela:** d18 (5 cargas × 9 políticas × 5 sementes), d22 (4 sementes limpas + 3 com máquina ocupada), suíte em 3 árvores, d23 (A1, b1 300 corridas, d17, d20 na árvore integrada)
- **Testes:** P-E22 4/4 (main e alpha.2), controle negativo falha como esperado; árvore integrada 1291 ok / 2 falhas de ambiente
- **Descobertas confirmadas:** D18-1 (Média, simulada), D21-1 e D21-2 (Baixa, física), sem conflito entre correções (integrada)
- **Resultados negativos:** reserva por idade custa +26% a +150% no p95 das leves e +5 a 8% de ociosidade; mesmo com P-E22 o CLI fica ~5× mais lento que o nativo
- **Métricas:** CLI −21% tempo médio por fluxo, −23% memória (37,0 → 28,4 MB), importação −44%
- **Evidências:** data/d18, data/d22/clean, data/d23, data/suites/a2_*.txt
- **Próxima investigação:** W3 (sobrecarga contínua), mutação de P-A18, custo do gateway de memória, relatório final
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-005 · 23:32Z (19h32 Cuiabá)
- **Tempo usado:** 1 h 28 min · **restante:** ~12 h 28 min até 08:00 Cuiabá (12:00Z)
- **Frentes:** D (DUET-027, P-A18 no módulo real), B (DUET-028, P-M25 diferencial e mutação)
- **Hipóteses:** H27 (reserva por idade limita a espera pela idade, não pelo prazo) confirmada no módulo real; H28.1 (P-M25 igual à base abaixo da janela) confirmada; H28.2 (sem vazamento de permissão) confirmada
- **Experimentos nesta janela:** testes do módulo adaptativo, suíte completa em 2 árvores, 2 rodadas de mutação em cada patch (12 + 12 mutantes), diferencial com 100 bases e 12.600 consultas
- **Testes:** P-A18 21/21, suíte 1243 ok / 8 falhas de ambiente (iguais à base); P-M25 7/7 + diferencial 1/1
- **Descobertas confirmadas:** nenhuma falha nova; dois buracos de teste encontrados pela mutação e fechados em cada patch
- **Resultados negativos:** 1 mutante vivo em cada patch, ambos equivalentes (código redundante, não falta de teste)
- **Métricas:** espera máxima da pesada 3291 → 1003 passos (−70%) no teste do módulo; sob fila crescendo 4936 → 1002 (−80%)
- **Evidências:** data/d18/mutation_real*.json, data/d28/*, data/suites/ma0.txt, ma_pa18.txt
- **Próxima investigação:** contexto do agente truncado sem aviso (DUET-026) como correção; gravação em lote no gateway de memória; reprodução das descobertas principais com novas sementes
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado
- **Observação:** o ambiente de nuvem reiniciou às ~23:28Z; os arquivos ficaram e tudo já estava copiado no armazenamento privado

## CP-006 · 23:48Z (19h48 Cuiabá)
- **Tempo usado:** 1 h 44 min · **restante:** ~12 h 12 min até 08:00 Cuiabá (12:00Z)
- **Frentes:** reprodução (DUET-031), F/continuidade (DUET-029), B (DUET-030), modularidade (DUET-032)
- **Hipóteses:** H29 (tarefas além de 8 ficam invisíveis e geram duplicação) confirmada; H30 (uma transação por operação reduz custo e remove escrita parcial) confirmada; H31 (conclusões não dependem das sementes) confirmada; "mais desconhecidos em mi25 é regressão" descartada
- **Experimentos nesta janela:** 18 corridas do agente simulado por árvore (DUET-029), 6 mutantes P-C29, 4 variantes × 3 repetições de gateway, 900 corridas de cancelamento, 3 sementes de reconciliação × 2 braços, 18 corridas do gateway m15b, grafo de importações em 3 árvores
- **Testes:** P-C29 6/6 (3 falham na main, controle negativo), suíte com P-C29 1223 ok / 8 falhas de ambiente iguais à base; mutação P-C29 6/6 mortos
- **Descobertas confirmadas:** D29-1 (Alta), D30-1 (Baixa), D32-1 (Baixa)
- **Resultados negativos:** ciclo mission ↔ trajectory não quebra a carga; resto das reproduções sem surpresa
- **Métricas:** duplicação de tarefa 47–49 de 60 sessões com 40 ativas → 0 com P-C29; gateway "as duas" propor −26%, ler −15%; leitura p50 do gateway −44% com P-M25; importar só a memória 121 → 29 ms com P-E22
- **Evidências:** data/d29, d30, d31, d32; RELATORIO_MISSOES.md DUET-029..032
- **Próxima investigação:** P-C29 sobre alpha.2 integrada; patch de transação única para quem integrar o I1; ataque com objetivos longos e parecidos no bootstrap
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-007 · 23:59Z (19h59 Cuiabá)
- **Tempo usado:** 1 h 55 min · **restante:** ~12 h 01 min até 08:00 Cuiabá (12:00Z)
- **Frentes:** continuidade (DUET-033, ataque ao meu P-C29), usabilidade e MCP/plugin (DUET-034), estabilidade (DUET-035)
- **Hipóteses:** H33 (corte fixo de 80 caracteres é ambíguo) confirmada; H34 (o comando instalado não passa pelo tratamento de erro) confirmada; H35 (concorrência perde gravações) descartada; H35b (processo morto corrompe ou trava o banco) descartada
- **Experimentos nesta janela:** 3 cenários × 2 políticas × 3 sementes em 4 árvores (DUET-033), custo do bootstrap até 5.000 tarefas, 6 + 4 mutantes, CLI real em 3 árvores, plugin OpenCode real em Node, 6 corridas de concorrência, 5 corridas com SIGKILL, 4 suítes completas
- **Testes:** P-C29.1 5/5 + 6/6; P-U34 6/6; suítes main + P-C29 + P-C29.1 1223/8, main + P-U34 1223/8, main pura 1223/8 (as 8 são de ambiente), alpha.2 integrada + P-C29 1299/2 igual à mesma árvore sem o patch
- **Descobertas confirmadas:** D33-1 (Média, no meu patch), D34-1 (Média), D34-2 (Baixa)
- **Resultados negativos:** teto de 50 do P-C29 ainda deixa 31 duplicatas com 70 tarefas (decisão do Maxx); nenhuma perda nem corrupção na concorrência
- **Métricas:** gravação na tarefa errada 96/180 → 0; mensagens de erro 673–1.417 → 38–92 caracteres (−89% a −95%); 64 processos: 0 perdas, p99 105 ms
- **Evidências:** data/d33, d34, d35; patches P-C29.1, P-C29+C29.1, P-U34
- **Próxima investigação:** erros pelo servidor MCP real (stdio); compatibilidade com outras versões de Python disponíveis no host; preparar o relatório final
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-008 · 00:15Z (20h15 Cuiabá)
- **Tempo usado:** 2 h 11 min · **restante:** ~11 h 45 min até 08:00 Cuiabá (12:00Z)
- **Frentes:** MCP independente e segurança (DUET-037), compatibilidade (DUET-036)
- **Hipóteses:** H36 (3.12 e 3.13 dão resultados diferentes) descartada; H37 (o agente recebe o motivo dos erros pelo MCP) refutada, o que confirma D37-1; H37b (o armazenamento limpa credenciais comuns) refutada, o que confirma D37-2; H37c (a ponte da alpha.2 entrega seus códigos de recusa) refutada, o que confirma D37-3
- **Experimentos nesta janela:** MCP real em stdio em 4 árvores, 2 políticas de agente × 3 sementes, 3 cenários da ponte em 2 árvores, 8 tipos de credencial em 3 árvores, 3 variantes de limpeza contra 24 credenciais e 31.290 linhas benignas, 40.000 entradas de equivalência, 5 + 9 mutantes, 4 suítes completas
- **Testes:** P-M37 6/6 (main e alpha.2), ponte 4/4; P-S37 13/13 (main e alpha.2); suítes main + P-M37 1223/8, main + P-S37 1223/8, alpha.2 + variante P-M37 1270/8, alpha.2 + P-S37 1270/8, todas com as mesmas falhas de ambiente das árvores sem patch
- **Descobertas confirmadas:** D37-1 (Média), D37-2 (Média), D37-3 (Média, só alpha.2)
- **Resultados negativos:** 1 mutante equivalente no P-M37 (scrub sem efeito hoje); a primeira e a segunda versão do P-S37 vazavam 2 credenciais ou alteravam 91 linhas de código
- **Métricas:** passos perdidos pelo agente cuidadoso 38–40/80 → 2–4/80; credenciais gravadas cruas 23/24 → 0/24; linhas benignas alteradas 0,21%; custo do scrub 1,7 → 26 µs (texto comum)
- **Evidências:** data/d36, data/d37; patches P-M37 (main), P-M37 variante alpha.2, P-S37
- **Próxima investigação:** inteligência adaptativa com dados novos; memória coletiva em escala maior; preparar o relatório final
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-009 — 2026-12-17 00:33Z
- **Tempo usado:** 2h29 de 13h56 (18%). **Restante:** ~11h27 (até 12:00Z / 08:00 Cuiabá)
- **Frente:** D (inteligência adaptativa) e E (distribuído) — DUET-038 concluída
- **Hipóteses:** H38 testada e descartada como formulada; P-A18.1 proposto e medido
- **Nº experimentos:** 24 execuções (2 árvores × 2 modos × 3 sementes × 4 políticas) + testes
- **Testes:** test_pa181 3/3 em ma181, 2/3 falham em ma (controle negativo); módulo 21/21; suíte ma181 1244/8 (mesmas 8 falhas da base)
- **Descobertas confirmadas:** D38-1 (Média, autoria própria), D38-2 (Baixa)
- **Resultados negativos:** P-A18 (meu) falha sob processos reais; hol1000 deixa pesada sem iniciar
- **Métricas:** espera máxima de pesada 841–1261 → 553–561 ms (−34% a −56%); ociosidade reservada −67% a −90%; leves p95 −11% a −13%
- **Evidências:** data/d38, patches/P-A18.1_heavy_only_reservation.patch
- **Próxima investigação:** memória coletiva em escala maior (B)
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-010 — 2026-12-17 00:49Z
- **Tempo usado:** 2h45 de 13h56 (20%). **Restante:** ~11h11
- **Frentes:** B (memória) e E (distribuído) — DUET-039 e DUET-040 concluídas
- **Hipóteses:** H39a, H39b confirmadas; H39c confirmada com custo (termo raro 3,5× mais lento, escrita +23%); P-D17 integrado fecha o caminho da função, não o da API do Store
- **Nº experimentos:** DUET-039: 4 escalas × 5 cenários × 3 árvores + custo de escrita (10 rodadas); DUET-040: 3 modos × 3 sementes × 12 cenários
- **Testes:** P-M39 9/9 (main e alpha.2), main 7 falham; P-D17 integrado 7/7, base 7 falham; mutação 7/7 e 7/7; suítes iguais às bases (main 1223/8, alpha.2 1270/8, mi 1254/2)
- **Descobertas confirmadas:** D39-1 (Média), D39-2 (Média), D39-3 (Baixa), D40-1 (Média), D40-2 (Baixa); correção da forma de reproduzir D17-6
- **Resultados negativos:** sem índice, a busca corrigida fica 4,5× mais lenta que com índice; patch P-D17 não protege a API do Store; dois mutantes sobreviveram na 1ª rodada
- **Métricas:** busca comum com 100 mil entradas 148 → 0,6 ms; compensações duplicadas S2 120 → 0 por semente, S3c 10–18 → 0 com dono explícito
- **Evidências:** data/d39, data/d40, patches P-M39 e P-D17 integrado
- **Próxima investigação:** fechar D40-1 com ficha exigida no passo final (P-D40) ou passar para segurança/aprovações em escala
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-011 — 2026-12-17 01:09Z
- **Tempo usado:** 3h05 de 13h56 (22%). **Restante:** ~10h51
- **Frentes:** A (segurança) — DUET-042 e DUET-043 concluídas; DUET-044 (compatibilidade Python 3.11) em andamento
- **Hipóteses:** H42 confirmada (leitura segue link trocado depois da validação, em main e alpha.2); H43 descartada (gravação da caixa de correio não sai da sandbox)
- **Nº experimentos:** DUET-042: 12 casos estáticos × 4 árvores, corrida de 2000 leituras × 2 alvos × 4 árvores, caminho real do broker 1000 + 2000 chamadas, processo confinado por Landlock 1500/5000 chamadas × 4 árvores, memória com arquivo de 512 MiB × 3 árvores; DUET-043: 3 casos estáticos + 2 corridas de 300 ciclos × 2 árvores
- **Testes:** P-S42 14/14 em alpha.2 (12 falham sem o patch), main + variante 10 ok e 3 pulados (8 falham sem o patch); mutação 9/9; suítes alpha.2 + P-S42 1270/8 e main + P-S42 1223/8, iguais às bases
- **Descobertas confirmadas:** D42-1 (Alta), D42-2 (Média), D42-3 (Baixa), D42-4 (Média, só main)
- **Resultados negativos:** token forjado com a chave roubada foi recusado (bom sinal de defesa em profundidade); escrita da caixa de correio resistiu a todos os ataques; 2 mutantes sobreviveram na 1ª rodada e revelaram um furo no próprio patch (corrigido)
- **Métricas:** vazamentos na corrida 245–304 de 2000 → 0; chave do supervisor lida por worker confinado 8–19 → 0; memória extra com arquivo de 512 MiB em main 512 MiB → 0
- **Evidências:** data/d42, data/d43, patches P-S42 (alpha.2 e main), tests/test_ps42_contained_open.py
- **Próxima investigação:** Python 3.11 sem instalar nada (pytest emprestado do 3.13 por caminho, sem instalação); depois índice FTS5 para memória grande
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado
- **Atenção:** DUET-042 é material de segurança não corrigido; fica só no armazenamento privado e não vai para o repositório público

## CP-012 — 2026-12-17 01:27Z
- **Tempo usado:** 3h23 de 13h56 (24%). **Restante:** ~10h33
- **Frentes:** A (compatibilidade) — DUET-044 concluída; B (memória) — DUET-045 concluída
- **Hipóteses:** H44 (incompatibilidade própria do 3.11) descartada na parte testável; H45 confirmada com custo
- **Nº experimentos:** DUET-044: 2 suítes no 3.11 + compilação de 87 módulos; DUET-045: 5 versões do protótipo, 2 escalas × 5 cenários × 2 árvores, pior caso 5 tamanhos de bloco, 12 corpora diferenciais × 300 consultas × 2 árvores, conferência de 188 caracteres, 12 mutantes
- **Testes:** P-M45 13/13 (sem o índice 7 ok, 6 pulados); mutação 6/6 mortos + 6 equivalentes; suíte main + P-M39 + P-M45 1223/8, igual à base
- **Descobertas confirmadas:** D45-1 (Média, na minha própria 1ª versão: letras que o Python dobra para ASCII escapavam do índice; achada pela comparação diferencial, corrigida antes de qualquer entrega)
- **Resultados negativos:** gravação +60%; termo frequente antigo ainda 60–80 ms; `iterdump` quebra com FTS5; exige SQLite ≥ 3.43
- **Métricas:** termo raro com 100 mil entradas 586 → 0,11 ms; etiqueta 604 → 0,09 ms; 3600 consultas idênticas à versão sem índice
- **Evidências:** data/d45, patches/P-M45_fts_candidates.patch, tests/test_pm45_fts_find.py
- **Próxima investigação:** aprovações em escala (identidade humana verificável, modo ausente), depois facilidade de uso
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-013 — 2026-12-17 01:39Z
- **Tempo usado:** 3h35 de 13h56 (26%). **Restante:** ~10h21
- **Frentes:** A (segurança) — DUET-046 concluída (privada); facilidade de uso — DUET-047 concluída; estabilidade — DUET-048 iniciada
- **Hipóteses:** H46 confirmada (3 falhas Médias no broker, iguais em main e alpha.2); H47 confirmada (Baixa: SKILL.md não ensina o formato do checkpoint); H48 aberta (disco cheio ou queda durante a criação das credenciais deixa arquivos vazios aceitos como válidos)
- **Nº experimentos:** DUET-046: 4 partes × 4 árvores, 10 mutantes, 2 suítes; DUET-047: ciclo roteirizado × 3 árvores + suíte
- **Testes:** P-A46 10/10 em main e alpha.2 (6 falham sem o patch), mutação 10/10; P-U47 6/6 (5 falham sem o patch); suítes a2+P-A46 1270/8, main+P-A46 1223/8, main+P-U47 1223/8, todas iguais às bases
- **Descobertas confirmadas:** D46-1, D46-2, D46-3 (Médias, privadas); D47-1 (Baixa); D47-2 repete D34
- **Resultados negativos:** o agente roteirizado ainda gasta 3 tentativas no checkpoint mesmo com P-U47 (a mensagem ajuda o próximo passo, não o primeiro palpite); o traceback só some com P-U34
- **Métricas:** memória retida por aprovações 400 → 0,1 MiB; pico de memória do coordenador com requisição de 256 MiB 512 → 0,9 MiB; 42% da saída do ciclo de uso gasta em erros
- **Evidências:** data/d46 (privado), data/d47, patches P-A46 (privado) e P-U47, tests/test_pa46_approvals_mailbox.py, tests/test_pu47_checkpoint_guidance.py
- **Próxima investigação:** DUET-048 estabilidade: disco cheio, queda na criação das credenciais e banco corrompido
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-014 — 2026-12-17 01:56Z
- **Tempo usado:** 3h52 de 13h56 (28%). **Restante:** ~10h04
- **Frentes:** estabilidade — DUET-048 concluída; tokens (CLI) — DUET-049 concluída; tokens (MCP) — DUET-050 concluída
- **Hipóteses:** H48 confirmada (credenciais vazias ou pela metade travam o coordenador; uma combinação é aceita como válida, privada); H49 confirmada (saída JSON indentada custa ~30% de pieces); H50 confirmada (mesmo desperdício no MCP, mais 10 blocos separados em list_active_tasks)
- **Nº experimentos:** DUET-048: 6 estados de queda × 4 árvores, varredura física de disco cheio em tmpfs (103 níveis × 2 árvores), 4 corrupções, 11 mutantes, custo de abertura (30 repetições); DUET-049: 7 comandos × 3 formatos × 3 árvores; DUET-050: 6 ferramentas por stdio × 3 árvores
- **Testes:** P-E48 13/13 em main e alpha.2 (9 falham sem o patch), mutação 9/11 (2 sobreviventes equivalentes); P-T49 4/4 (2 falham sem); P-T50 8/8 (6 falham sem); suítes main+P-E48 1223/8, alpha.2+P-E48 1270/8, main+P-T49 1223/8, main+P-T50 1223/8, todas iguais às bases
- **Descobertas confirmadas:** D48-1 (Média), D48-2 (Baixa), D48-3 (Média, privada), D48-4 (Baixa); D49-1 (Baixa), D49-2 (recomendação); D50-1 (Baixa)
- **Resultados negativos:** checkpoint com disco cheio falha limpo e recupera (positivo); corrupção do banco falha fechada nos 4 casos; P-E48 encarece a primeira abertura em ~1,2 ms; structuredContent já era compacto
- **Métricas:** disco cheio: 2 de 103 níveis envenenavam a instalação (main) → 0 de 103 (P-E48); saída do CLI 3976 → 2771 pieces (−30,3%); texto MCP 3718 → 2608 pieces (−29,9%)
- **Evidências:** data/d48 (D48-3 privado), data/d49, data/d50, data/suites, patches P-E48, P-T49, P-T50, tests/test_pe48_credentials.py, test_pt49_output_format.py, test_pt50_mcp_compact.py
- **Próxima investigação:** modularidade (dependências entre módulos e importações cruzadas); depois distribuído (30%, a mais baixa)
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-015 — 2026-12-17 02:12Z
- **Tempo usado:** 4h08 de 13h56 (30%). **Restante:** ~9h48
- **Frentes:** modularidade — DUET-051 concluída (revisão da minha P-E22); E (distribuído) — DUET-052 concluída
- **Hipóteses:** H51 confirmada (todo comando carrega o pacote inteiro; a minha P-E22 quebrava o acesso a submódulos como atributo); H52 confirmada (agentes em namespaces de PID diferentes na mesma pasta se atropelam)
- **Nº experimentos:** DUET-051: grafo de importação × 2 árvores, partida 30 repetições × 4 árvores, ciclo de 7 comandos, 6 mutantes; DUET-052: 4 cenários × 5 repetições × 4 árvores (medição física com unshare), simulação de identity_unknown × 4 árvores, 7 mutantes
- **Testes:** P-O51 9/9 em main e alpha.2 (4 falham sem); P-D52 9/9 em main e alpha.2 (8 falham sem); mutação P-O51 5/6 (1 equivalente), P-D52 7/7; suítes main+P-O51 1223/8, alpha.2+P-O51 1270/8, main+P-D52 1223/8, alpha.2+P-D52 1270/8, todas iguais às bases
- **Descobertas confirmadas:** D51-1 (Baixa, na minha própria P-E22), D51-2 (Baixa); D52-1 (Média; Alta se compartilhar a pasta entre contêineres for uso suportado), D52-2 (Baixa, simulação)
- **Resultados negativos:** o resto da partida (~140 ms) vem de storage, telemetria e adaptador de memória, não da importação do pacote; P-D52 não cobre execuções antigas sem owner_host nem expira host morto sozinha; nada testado em máquinas separadas ou disco de rede
- **Métricas:** import do CLI 138 → 76 ms (−45%), `--help` 180 → 108 ms (−40%), ciclo 1251 → 951 ms (−24%); agentes em contêineres: 15/15 corridas com worker vivo marcado interrompido, reserva duplicada e resultado perdido → 0/15
- **Evidências:** data/d51, data/d52, data/suites, patches P-O51 (main e alpha.2), P-D52 (main e alpha.2), tests/test_po51_lazy_init.py, tests/test_pd52_foreign_runs.py
- **Próxima investigação:** comparação com agentes nativos (frente G) ou limiar adaptativo com o despachante real, depois de conferir sobreposição com DUET-021, 027 e 038
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-016 — 2026-12-17 02:35Z
- **Tempo usado:** 4h31 de 13h56 (32%). **Restante:** ~9h25
- **Frentes:** validação integrada (G e todas as dimensões) — DUET-053 concluída; memória coletiva (B) — DUET-054 concluída
- **Hipóteses:** H53a confirmada (16 correções juntas em main e alpha.2, um conflito de texto resolvido); H53b descartada para tempo (o ganho é de P-O51); H54a confirmada (19 correções na árvore do PROBATIO 002, P-M39/M45 rebaseadas); H54b descartada (P-M39 só muda qual versão some)
- **Nº experimentos:** 4 árvores integradas montadas; 7 suítes completas; nativo 3 sementes × 30 fluxos × 5 árvores; contêineres 4 cenários × 5 × 3 árvores; MCP × 4 árvores; janela verificada 2 ordens × 6 tamanhos × 4 árvores; custo 3 tamanhos × 4 árvores; 8 mutantes
- **Testes:** main integrada 1228/8, alpha.2 integrada 1275/8, PROBATIO integrada 1259/2, +P-F54 1254/2 e 1259/2, todas com as falhas das bases; testes das correções: 144 (main), 151 (alpha.2), 166 (PROBATIO final), todos ok; P-F54 10/10, sem ela 2 e 6 falham; mutação 8/8
- **Descobertas confirmadas:** D53-1 (Baixa, +24,6 KB fixos por instalação), D53-2 (observação: P-C29 aumenta o bootstrap, P-T50 compensa); D54-1 (Média: 100 notas não verificadas escondem um fato verificado na busca por texto)
- **Resultados negativos:** minha P-F54 v1 apagava motivos do diagnóstico e foi recusada pela suíte; P-T50 e P-M39/M45 não entram limpas depois de outras correções; mesmo integrado, o CLI segue ~5× o nativo
- **Métricas:** fluxo main 532–556 → 422–437 ms, alpha.2 548–555 → 439–455 ms; memória 36–39 → 27–28 MB; texto MCP −27% nas duas; busca verificada com 10.000 notas: integrada 4,9 ms e correta contra 21,4 ms e errada na base
- **Evidências:** data/d53, data/d54, data/suites (mint, a2int53, miint, mif54, miintf54), patches P-T50_on_P-M37, P-T50_alpha2_on_P-M37, P-M39_P-M45_on_PROBATIO002, P-F54 (2), scripts d53_stack.sh, apply_pt50.py, apply_pf54.py, e54_*.py, mutate_pf54.py, tests/test_pf54_*, variantes legacy_trust
- **Próxima investigação:** reprodução com sementes novas das descobertas Médias desde DUET-039 (como DUET-031 fez para as anteriores), depois matriz das 12 dimensões para o relatório final
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-017 — 2026-12-17 02:55Z
- **Tempo usado:** 4h51 de 13h56 (35%). **Restante:** ~9h05
- **Frente:** reprodução com sementes novas (todas as frentes) — DUET-055 concluída
- **Hipóteses:** H55 descartada ("a busca integrada muda resultados"): a diferença contra a main pura vem da correção da janela (P-M39); contra main + P-M39, 0 diferenças
- **Nº experimentos:** b1 1.200 corridas; t29 e t33 em 6 árvores × 3 sementes; d40 9 corridas; s35b 6; d38 fis 6 corridas de 80 s; d45 12 corpora × 300 consultas
- **Testes:** nenhuma suíte nova nesta rodada (as suítes das árvores integradas são de CP-016)
- **Descobertas:** nenhuma nova; 7 descobertas reproduzidas nas bases e zeradas nas árvores integradas (D14, D29, D33-1, D38-1, D40-1, D35 sem dano, D45 sem diferença)
- **Resultados negativos:** D38-1 não aparece com carga menor (semente 4); a primeira comparação diferencial usou a referência errada; teto de 50 segue deixando 33 duplicatas com 70 tarefas
- **Métricas:** cancelamento sobrescrito main 61,7%, alpha.2 12,3%, integradas 0%; pesada no despachante ma até 1.479 ms, ma181 559–562 ms; compensações duplicadas mi S2 100%, integrada 0%
- **Evidências:** data/d55, scripts/d55_*.sh, scripts/d55_summarize.py
- **Próxima investigação:** custo e regressão das correções integradas sob carga mista longa (estabilidade), depois preparar a matriz das 12 dimensões
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-018 — 2026-12-17 03:21Z
- **Tempo usado:** 5h19 de 13h56 (38%). **Restante:** ~8h37
- **Frentes:** estabilidade e eficiência — DUET-056 concluída; segurança integrada (A) — DUET-057 em execução
- **Hipóteses:** H56 confirmada (as bases perdem ritmo pela busca; as integradas não); H57 aberta: os ataques de DUET-037/042/043/046/048 continuam bloqueados com todas as correções juntas
- **Nº experimentos:** 6 corridas de carga mista de 240 s (578 mil operações)
- **Testes:** sem suíte nova
- **Descobertas:** nenhuma nova; D39-2 reproduzida sob carga mista
- **Resultados negativos:** bootstrap das integradas 2× mais lento com 60 tarefas ativas (+0,2 ms, efeito conhecido de P-C29)
- **Métricas:** ritmo em 4 min main −66%, alpha.2 −60%, mi −58%; integradas −4% a +5%; busca p50 final 38–42 ms nas bases contra 2,6–3,2 ms; memória máxima 43 MB contra 36 MB; 0 erros
- **Evidências:** data/d56, scripts/s56_soak.py, d56_batch.sh, d56_summarize.py
- **Próxima investigação:** concluir DUET-057; depois montar a matriz das 12 dimensões e começar o rascunho do relatório final
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-019 — 2026-12-17 03:37Z
- **Tempo usado:** 5h33 de 13h56 (40%). **Restante:** ~8h23
- **Frentes:** segurança integrada (A) — DUET-057 concluída; estabilidade (G) — DUET-058 em execução (correção para D57-1)
- **Hipóteses:** H57 confirmada (os ataques de DUET-037/042/043/046/048 seguem bloqueados com todas as correções juntas); H58 aberta: verificar o banco na abertura e converter os danos num erro só recusa todos os danos de página sem quebrar nada nas suítes e com custo aceitável
- **Nº experimentos:** 13 scripts de ataque × até 5 árvores; 180 bancos danificados (6 árvores × 15 sementes × 2 tipos) + 90 com uso pela API; protótipo P-D57 com 15 testes e 5 mutações; medição de custo da abertura até 300 MB
- **Testes:** suítes completas com P-D57: main 1.238 aprovados (1.223 + 15), alpha.2 1.285, main integrada 1.243, alpha.2 integrada 1.290, `miintf54` 1.274; falhas só as ambientais já conhecidas (8, 8, 8, 8, 2). Mutações: 5 de 5 detectadas
- **Descobertas:** D57-1 Média (estabilidade): o coordenador abre e usa um banco danificado sem verificar, com três tipos de erro diferentes. Corrige a minha conclusão D48-4 ("falha fechado")
- **Resultados negativos:** a minha afirmação de DUET-048 estava errada por poucas sementes; com um byte invertido dentro de um snapshot, a verificação do SQLite passa e o dano só aparece ao ler aquela tarefa (o protótipo nomeia a tarefa, mas não evita o dano)
- **Métricas:** danos de página que abriam: main 6 de 15, integradas 7 a 9 de 15; com P-D57 em main: 15 de 15 recusados com o mesmo erro; abertura com verificação: 2,4 ms (1 MB), 7,2 ms (10 MB), 58 ms (100 MB), 172 ms (300 MB), contra cerca de 2 ms sem
- **Evidências:** data/d57 (summary_security.txt, corrupt_*), data/d58, scripts/d57_*.sh, s57_corrupt_many.py, s57_trace.py, s58_check_cost.py, patches/P-D57_main.patch, tests/test_d57_store_integrity.py. **Material privado**
- **Próxima investigação:** fechar DUET-058 (danos nas árvores integradas com P-D57); depois a matriz das 12 dimensões
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-020 — 2026-12-17 03:53Z
- **Tempo usado:** 5h49 de 13h56 (41%). **Restante:** ~8h07
- **Frentes:** DUET-058 fechada (P-D57); matriz das 12 dimensões rascunhada (MATRIZ_12D.md, privado); DUET-059 (A/F, autoridade humana verificável) concluída
- **Hipóteses:** H58 confirmada em parte; H59 confirmada em parte: o modo estrito opcional fecha os caminhos pelas interfaces do produto, e o que depende da mesma conta do SO só fecha com contas separadas
- **Nº experimentos:** bateria de 13 ataques em 4 configurações e 2 árvores integradas; 21 testes novos; 11 mutações; 3 suítes completas; medição de custo com até 1000 revogações; ferramenta do lado humano testada de ponta a ponta
- **Testes:** main+P-H59 8 falhas / 1244 (lista igual à de main); main+16+P-H59 8 / 1249 (igual); candidata PROBATIO+P-F54+P-H59 2 / 1280 (igual); mutações 11 de 11 pegas
- **Descobertas:** ataques aceitos: main 8 de 9; com P-H59 sem chave 6 de 9 (guarda de worker na aprovação de trajetória); com chave na mesma conta 5 de 13 (A2, A4, A7, A9a, A9b); com contas separadas 0 de 13. Na minha própria correção: D59-1 (concessão por projeto não funcionava na CLI, corrigida) e D59-2 (118 ms por verificação com 1000 revogações; 0,22 ms com cache)
- **Resultados negativos:** a concessão é credencial ao portador; na mesma conta o worker a lê e a usa dentro do escopo (A7); a troca da chave pública é só detectada depois, com a chave fixada no ambiente; tokens de capacidade continuam presos à chave do supervisor
- **Métricas:** resolver o principal 0,023 ms sem chave, 0,26 ms com chave e concessão; aceitos 8/9 → 5/13 (mesma conta) → 0/13 (contas separadas)
- **Evidências:** data/d59, scripts/e59_strict_attacks.py, s59_cost.py, h59_grant_tool.py, patches/P-H59_on_mint.patch (12d1bf90), P-H59_tests.patch (c398a45d), tests/test_h59_human_authority.py. **Material privado**
- **Próxima investigação:** DUET-060: vincular a concessão a uma chave efêmera do coordenador (fecha A7 sem contas separadas?) ou retomar D20-1; depois começar o esqueleto do relatório final
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-021 — 2026-12-17 04:10Z
- **Tempo usado:** 6h06 de 13h56 (44%). **Restante:** ~7h50
- **Frentes:** DUET-060 (F, MCP com concessão humana) concluída, com P-H60.1; DUET-061 (estabilidade, dano depois da abertura) em andamento
- **Hipóteses:** H60 confirmada em parte: com chave, cliente MCP estranho é recusado (0 de 4) e o agente fica preso ao projeto e às operações da concessão; na mesma conta ele ainda lê a concessão e pode mexer no contador. H61 confirmada até aqui: com o banco já aberto, o dano aparece como DatabaseError cru em várias leituras, não só em resume
- **Nº experimentos:** DUET-060: 8 ataques MCP por stdio em 3 configurações, 5 testes, 7 mutações, 3 suítes. DUET-061: 30 ensaios de dano depois da abertura por árvore (main+P-D57, main+16+P-D57, main+16+P-D57.1), 18 testes, 9 mutações, 2 suítes, medição de custo com 7 rodadas intercaladas
- **Testes:** main+16+P-H60.1 8 falhas / 1254 (lista igual à de main); main+16+P-D57.1 8 / 1261 (igual); mutações H60 7 de 7 e D57.1 9 de 9 pegas
- **Descobertas:** D60-1 na minha correção (usos gastos por categoria inválida) corrigida em P-H60.1. D61-1: em main+16+P-D57, 7 de 15 ensaios de páginas aleatórias dão DatabaseError cru em contexto, bootstrap, nova tarefa, checkpoint e histórico de execuções; com P-D57.1, 0 de 30. CLI: com P-U34 a CLI já sai com código 2 e JSON limpo no banco danificado; o traceback só aparece em main+P-D57 sem P-U34
- **Resultados negativos:** P-D57.1 não verifica checksum de cada snapshot; dano que o SQLite não percebe continua passando; custo medido sob carga de fundo
- **Métricas:** erros crus depois da abertura 7/15 → 0/15 (páginas) e 0/15 → 0/15 (bytes trocados); custo do cursor protegido +0,8 µs por SELECT (+15%), +6 µs por contexto (+13%), +5 µs por tarefa lida (+34%)
- **Evidências:** data/d61, scripts/s61_post_open.py, s61_cost.py, m61_mutations.py, patches/P-D57.1_on_D57.patch, P-D57.1_tests.patch, tests/test_d61_guarded_reads.py. **Material privado**
- **Próxima investigação:** fechar DUET-061 nas árvores integradas (PROBATIO e alpha.2, em execução); depois esqueleto do relatório final e escolha do próximo alvo da lista de pendências
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado

## CP-022 — 2026-12-17 04:29Z
- **Tempo usado:** 6h25 de 13h56 (46%). **Restante:** ~7h31
- **Frentes:** DUET-061 fechada (P-D57.1 nas 5 árvores); DUET-062 (ordem de aplicação) e DUET-063 (tempo por comando, P-E63) fechadas; entrega parcial salva e anexada à tarefa a pedido do Maxx (04:26Z); DUET-064 (pilha completa: integradas + P-D57 + P-D57.1 + P-H59/H60.1 + P-E63) em execução
- **Hipóteses:** H61 confirmada; H62: só 2 dependências de ordem, ambas de texto (P-M39 antes de P-M45, P-M37 antes de P-T50); H63 confirmada (urllib/http/email e tomllib carregados sem uso)
- **Nº experimentos:** 150 ensaios de dano depois da abertura; 84 ordens de aplicação (42 por base, metade com restrição); 3 árvores × 4 comandos × 9 rodadas de tempo; 7 suítes completas; 13 mutações
- **Testes:** P-D57.1 em 5 árvores e P-E63 em 3, todas as suítes com a mesma lista de falhas das bases; mutações D57.1 9 de 9, E63 4 de 4
- **Descobertas:** D61-1 (dano com banco aberto chegava como DatabaseError cru em contexto, bootstrap, nova tarefa, checkpoint e histórico) corrigida; D63-1 Baixa (27 a 29 ms por comando importando rede sem uso) corrigida; com as 2 restrições, 42 de 42 ordens dão árvore idêntica byte a byte
- **Resultados negativos:** depois de P-E63 ainda sobram ~100 ms de importação do próprio pacote por comando; só cai com carga sob demanda dos subsistemas (D32-1) ou processo vivo; ordens da árvore do PROBATIO não testadas
- **Métricas:** erros crus 7/15 → 0/15; context 136 → 115 ms (main integrada), 149 → 118 ms (alpha.2 integrada); custo do cursor protegido +1 a +4 µs por leitura
- **Evidências:** data/d61, data/d62, data/d63; patches P-D57.1_on_D57.patch (9d11fbfd), P-E63_lazy_stdlib.patch (c6168e27); veritas-externa-001-entregas/veritas-externa-001_parcial.tar.gz. **Material privado**
- **Próxima investigação:** resultado da pilha completa (suítes, ataques de autoridade humana, cliente MCP estranho, dano depois da abertura) nas três árvores; depois começar o RELATORIO_FINAL.md
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado; repositório conferido como público às 04:24Z, nada publicado

## CP-023 — 2026-12-17 04:49Z
- **Tempo usado:** 6h45 de 13h56 (48%). **Restante:** ~7h11
- **Frentes:** DUET-064 (todas as minhas correções juntas nas três árvores integradas), DUET-065 (uso da concessão gasto sem worker) e DUET-066 (ativação de proposta aprovada) fechadas
- **Hipóteses:** H64 confirmada (a pilha não muda nenhum efeito medido isoladamente); H65 confirmada; H66 confirmada
- **Nº experimentos:** 9 suítes completas; 9 rodadas de ataques de autoridade humana; 6 rodadas do cliente MCP estranho; 90 ensaios de dano depois da abertura; 6 rodadas de e65 e 6 de e66; 15 medições de tempo por comando em 2 árvores; 11 mutações
- **Testes:** P-H65 (8 testes) e P-H66 (7 testes) nas três árvores; suítes com a mesma lista de falhas das bases; mutações P-H65 7 de 7, P-H66 3 de 3 mais 1 equivalente
- **Descobertas:** D65-1 Baixa (3 falhas que nunca chegam a um worker esgotam uma concessão de 3 usos) corrigida por P-H65; D66-1 Baixa (worker ativava proposta que o humano aprovou) corrigida por P-H66; a pilha completa não custa tempo mensurável (119 ms contra 120 ms)
- **Resultados negativos:** a alpha.2 integrada nunca tinha recebido P-H59/P-H60 e se comportou igual às outras; continua aberto o que depende da mesma conta do SO (A2, A4, A7, A9)
- **Métricas:** usos gastos sem worker 3/3 → 0/3; ativação por worker 2/2 → 0/2, humano com concessão continua ativando; suítes +62 (pilha), +8 (H65), +6 (H66) testes sem regressão
- **Evidências:** data/d64, data/d65, data/d66; patches P-H65_refund.patch (072babf0), P-H66_activation.patch (d0b850f6). **Material privado**
- **Próxima investigação:** começar o RELATORIO_FINAL.md (13 seções) e, em paralelo, testar a ordem de aplicação na árvore do PROBATIO
- **Créditos/cotas:** nenhuma API paga, nenhum agente real usado, nenhum worker lançado; nada publicado (repositório público)

## CP-024 — 2026-12-17 05:03Z
- **Tempo usado:** 6h59 de 13h56 (50%). **Restante:** ~6h57
- **Frentes:** DUET-067 (ordem de aplicação na árvore do PROBATIO) fechada; primeira versão do RELATORIO_FINAL.md (13 seções) escrita; DUET-068 (invariante que barra a ativação) fechada
- **Hipóteses:** H67 confirmada (com 3 restrições de texto, 21 de 21 ordens dão a mesma árvore); H68 confirmada
- **Nº experimentos:** 4 rodadas de 21 ordens (DUET-067); 18 rodadas de e68 (9 árvores × 2 papéis); 7 de e68b (ativação ponta a ponta); 3 suítes completas; 7 mutações
- **Testes:** P-I68, 9 testes: 9 de 9 nas três árvores `_full68`, 7 de 9 falham sem a correção; mutações 7 de 7; suítes com a mesma lista de falhas das bases (+10 aprovados)
- **Descobertas:** D68-1 Média (worker rebaixa ou troca a definição do invariante e a ativação passa sem o token administrativo que o código exige para desligar essa verificação); D68-2 Média (id de invariante é global: o mesmo nome noutra tarefa apaga o portão da primeira); D68-3 observação (invariante sem prova confia em quem relata)
- **Resultados negativos:** os controles C0/C1 seguraram (avaliação e dispensa sem token num invariante com prova são recusadas); a correção completa de D68-2 pede migração do banco e não foi feita
- **Métricas:** ativação indevida 6/6 nas bases → 0/6 com P-I68; achados totais 10 Altas, 28 Médias, 23 Baixas, 2 observações
- **Evidências:** data/d68, patches P-I68_invariant_guard.patch (32669497), P-I68_tests.patch (1e50fbf5); RELATORIO_FINAL.md v1. **Material privado**
- **Próxima investigação:** atualizar o relatório final e a matriz com DUET-068; procurar outros `INSERT OR REPLACE` com chave global que apaguem registros de outra tarefa
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada no GitHub (repositório ainda público às 04:55Z)

## CP-025 — 2026-12-17 05:20Z
- **Tempo usado:** 7h16 de 13h56 (52%). **Restante:** ~6h40
- **Frentes:** DUET-069 (troca direta do plano ativo) fechada; DUET-070 (plano de voo e pouso) com protótipo e testes; DUET-071 (checkpoint apaga bloqueio de rota) aberta
- **Hipóteses:** H69 confirmada; H70 confirmada; H71 confirmada nas bases (o teste e2e do projeto documenta que um checkpoint limpa o desvio, então a mudança proposta é só para o checkpoint do worker)
- **Nº experimentos:** 9 rodadas de e69; 6 de e70 (12 ataques cada); 4 de e71; 6 suítes completas; 15 mutações
- **Testes:** P-R69 8 de 8 nas três `_full69` (3 de 8 falham sem); P-F70 9 de 9 nas `_full70` (7 de 9 falham sem); P-D71 4 de 4 em `mint_full71` (1 falha sem, 3 são de compatibilidade); suítes `_full69` +8 e `_full70` +9 sem mudar a lista de falhas
- **Descobertas:** D69-1 **Alta** (`dag-revision --set` troca o plano ativo sem proposta, aprovação, invariante, token nem concessão, também no modo estrito); D70-1 e D70-2 Médias (worker reescreve o plano de voo, aprova o próprio pouso e conclui a tarefa); D70-3 Baixa (`allowed_paths: ["/"]` bloqueia tudo); D70-4 observação (evidência textual sem artefato passa no pouso); D71-1 em classificação (o worker apaga o próprio bloqueio de rota com um checkpoint)
- **Resultados negativos:** os controles seguraram (aprovar/ativar no modo estrito, pouso sem verificação, passo fora da área); Y7 de P-R69 é mutante equivalente; com o papel omitido, o worker ainda aprova o pouso com texto livre
- **Métricas:** troca do plano por worker 2/2 → 0/2 em todas as árvores; ataques ao plano de voo 12/12 → 1/12 (o do papel omitido); achados: 11 Altas, 30 Médias, 24 Baixas, 3 observações
- **Evidências:** data/d69, data/d70, data/d71; patches P-R69 (1f1860d6), P-F70 (a9b4fae7). **Material privado**
- **Próxima investigação:** fechar DUET-071 (patch, mutações, suítes), atualizar relatório final e matriz, sincronizar
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada no GitHub (repositório público)

## CP-026 — 2026-12-17 05:34Z
- **Tempo usado:** 7h30 de 13h56 (54%). **Restante:** ~6h26
- **Frentes:** DUET-071 fechada (suítes); DUET-072 fechada (livro de recursos: retenção e autorização declarada); DUET-073 fechada (confirmação de efeito aplicado contorna P-L72); DUET-074 fechada (varredura dos métodos que gravam, resultado negativo)
- **Hipóteses:** H72 confirmada; H73 confirmada (inclusive com P-L72 aplicado); H74 refutada (nenhuma porta nova sem guarda que mude um portão)
- **Nº experimentos:** e72 em 7 árvores; e73 em 7 árvores (5 casos cada); 2 varreduras estáticas; 9 suítes completas (`_full71`, `_full72`, `_full73`); 12 mutações
- **Testes:** P-L72 5 de 5 nas três `_full72` (3 falham sem); P-C73 8 de 8 nas três `_full73` (6 falham sem; 2 são de compatibilidade); suítes `_full72` +5 e `_full73` +8 sem mudar a lista de falhas
- **Descobertas:** D72-1 Média (worker retém recurso incerto e libera a ativação); D72-2 Baixa; D72-3 Baixa (autorização da compensação é um sim/não do chamador; o worker apagou um arquivo protegido); D73-1 Média (worker confirma efeito inexistente e libera a ativação mesmo com P-L72); D73-2 e D73-3 Baixas
- **Resultados negativos:** `update_node_status` não tem guarda, mas nenhum portão lê o status do nó; a primeira versão dos testes de P-C73 deixava passar 2 mutações (corrigido com 2 testes novos); P-L72 não aplicava na família PROBATIO por causa de P-D41 (fiz a variante `_probatio`)
- **Métricas:** ataques ao livro de recursos 3/3 → 0/3 com P-L72; desvio pela confirmação 1/1 → 0/1 com P-C73; achados: 11 Altas, 32 Médias, 29 Baixas, 3 observações (75)
- **Evidências:** data/d72, data/d73, data/d74; patches P-L72 (5d3631a5 e variante 97d70fed), P-C73 (332d19c0). **Material privado**
- **Próxima investigação:** DUET-075, quanto do tempo de importação por comando sobra para carregar subsistemas sob demanda (D32-1), com medição repetida
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada no GitHub (repositório público)

## CP-027 — 2026-12-17 05:51Z
- **Tempo usado:** 7h47 de 13h56 (56%). **Restante:** ~6h09
- **Frentes:** DUET-075 fechada (P-L75, telemetria sob demanda); DUET-076 fechada (ataques 068–073 com todas as correções juntas); DUET-077 fechada (subsistemas sob demanda, resultado negativo); DUET-078 em andamento (as correções juntas no Python 3.11 e 3.12)
- **Hipóteses:** H75 confirmada (−8 a −20 ms por comando); H76 confirmada (18 de 18 iguais às referências); H77 refutada (construtores < 0,1 ms); H78 em teste (nenhum teste que passa na base deixa de passar na árvore integrada, na mesma versão do Python)
- **Nº experimentos:** 2 rodadas pareadas de tempo por comando (30 pares cada); replay de 6 ataques × 3 árvores + 2 controles negativos; 10 perfis de abertura do Store; 6 suítes `_full75` no 3.13; 12 suítes (6 árvores × 3.11/3.12) rodando
- **Testes:** P-L75 3 de 3 (1 falha sem); suítes `_full75` com a mesma lista de falhas da base nas três famílias; 6 de 6 mutações em P-L75
- **Descobertas:** nenhum achado novo de segurança. Parcial de DUET-078 (main): 0 testes pioraram no 3.12 e no 3.11; 3 arquivos de teste meus não são portáteis (2 quebram a coleta sem o pacote `mcp`; 1 assume o comportamento do `pathlib` do 3.13). Correção dos testes preparada; aplico quando as suítes terminarem
- **Resultados negativos:** criar subsistemas sob demanda não ganha nada mensurável; no 3.11, a árvore integrada roda 144 testes a mais que a main porque a importação sob demanda (P-O51) não toca a `cryptography` quebrada do ambiente (efeito de ambiente, não correção de compatibilidade)
- **Métricas:** import de storage 110–137 ms (main) → 35–38 ms (integrada); 22 classes `@dataclass` custam 11–14 ms; achados: 11 Altas, 32 Médias, 29 Baixas, 3 observações (75)
- **Evidências:** data/d75, data/d76, data/d77, data/d78 (parcial); patch P-L75 (ed4324bc). DUET-076 e 078 são **material privado**
- **Próxima investigação:** fechar DUET-078 (alpha.2 e PROBATIO nas duas versões; aplicar a correção dos testes e repetir os 3 arquivos no 3.11, 3.12 e 3.13)
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-028 — 2026-12-17 06:06Z
- **Tempo usado:** 8h02 de 13h56 (58%). **Restante:** ~5h54
- **Frentes:** DUET-078 fechada (compatibilidade das correções juntas no 3.11 e 3.12); DUET-079 fechada (soma de verificação por tarefa); DUET-080 começando (autorização da compensação irreversível no modo estrito)
- **Hipóteses:** H78 confirmada para o código (0 testes pioram) e refutada para 3 testes meus (D78-1); H79 confirmada (60 de 60 silenciosas → 120 de 120 detectadas)
- **Nº experimentos:** 12 suítes completas (6 árvores × 3.11/3.12); 3 arquivos × 3 árvores × 3 versões depois de P-T78; 10 mutações de P-T78; 180 trocas de letra no arquivo do banco em 5 árvores; 8 mutações de P-K79; 6 suítes no 3.13 (`_full75` com P-T78 e `_full79`); 6 medições de custo
- **Testes:** P-T78 10 de 10 mutações; P-K79 8 de 8 testes nas três `_full79` (7 falham sem), 8 de 8 mutações; suítes `_full79` +8 com a mesma lista de falhas das bases
- **Descobertas:** D78-1 Baixa (testes meus de P-E63, P-H60 e P-H65 não eram portáteis para 3.11/3.12; corrigido por P-T78). DUET-079 mede o resíduo de D57-1 (texto trocado passa sem aviso) e entrega P-K79 como opção
- **Resultados negativos:** nenhum teste da base piora nas árvores integradas no 3.11 e no 3.12; `quick_check` não acusa nenhuma das 180 trocas de letra
- **Métricas:** achados: 11 Altas, 32 Médias, 30 Baixas, 3 observações (76); P-K79 custa +2 a +8 µs por leitura de tarefa
- **Evidências:** data/d78, data/d79; patches P-T78 (b7ebcff1), P-K79 (0ec1b9c2, testes b2713771). DUET-078 e 079 são **material privado**
- **Próxima investigação:** DUET-080, se no modo estrito um processo que omite o papel ainda autoriza sozinho a compensação irreversível (resíduo de D72-3), e uma concessão humana para isso
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-029 — 2026-12-17 06:24Z
- **Tempo usado:** 8h20 de 13h56 (60%). **Restante:** ~5h36
- **Frentes:** DUET-080 fechada (concessão humana para a compensação irreversível no modo estrito, P-G80); DUET-081 fechada (caminhos relativos do plano de voo, P-P81); DUET-082 em andamento (escopo do livro de recursos quando há plano de voo, P-B82)
- **Hipóteses:** H80 confirmada (quem omite o papel autorizava sozinho a compensação irreversível nas 3 famílias integradas); H81 confirmada (caminho relativo valia a partir do diretório de quem chama: 12 liberações indevidas e 18 bloqueios indevidos em 54); H82 confirmada (com plano, o livro aceita arquivo fora dos caminhos permitidos e a compensação o apaga ou sobrescreve; a cópia é gravada antes de ser conferida)
- **Nº experimentos:** 21 cenários de compensação; 54 cenários de caminho (9 × 6 árvores); 30 cenários do livro (5 × 6 árvores); 10 + 9 + 9 mutações; 15 suítes completas
- **Testes:** P-G80 10 de 10 (7 falham sem); P-P81 8 de 8 nas integradas, 7 + 1 pulado nas bases; P-B82 9 de 9 nas 6 árvores (4 falham sem); mutações P-G80 10/10, P-P81 9/9, P-B82 9/9 (uma escapou de cada uma das duas últimas na primeira rodada; reforcei os testes)
- **Descobertas:** D80-1 Baixa (lacuna do meu P-H59), D81-1 Média, D81-2 Baixa, D82-1 Baixa e D82-2 Baixa (a confirmar no relatório). D70-3 corrigido por P-P81
- **Resultados negativos:** sem plano de voo o livro continua aceitando qualquer caminho, por desenho (oito testes do próprio projeto dependem disso)
- **Métricas:** achados: 11 Altas, 33 Médias, 34 Baixas, 3 observações (81, contando DUET-082); suítes `_full82` integradas 8/1386, 8/1433 e 2/1417 com a mesma lista de falhas das bases
- **Evidências:** data/d80, data/d81, data/d82 (parcial); patches P-G80, P-P81, P-B82. **Material privado**
- **Próxima investigação:** fechar DUET-082 (suítes das bases, relatório), depois DUET-083
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-030 — 2026-12-17 06:40Z
- **Tempo usado:** 8h36 de 13h56 (62%). **Restante:** ~5h20
- **Frentes:** DUET-082 fechada (escopo do livro de recursos com plano de voo, P-B82); DUET-083 fechada (pasta trocada por link depois do registro, P-L83); DUET-084 fechando (cópias de segurança com segredo e permissões da pasta de dados, P-S84 e P-R84)
- **Hipóteses:** H83 confirmada (a compensação seguia o link e apagava ou sobrescrevia arquivo fora do projeto: 24 de 48 errados antes, 48 de 48 certos depois); H84 confirmada (a limpeza de segredos estragava a cópia informada e as 3 bases gravavam o texto estragado no arquivo do usuário; cópias cruas ficavam depois da compensação; outra conta do computador lia banco e cópias)
- **Nº experimentos:** 48 cenários de link (8 × 6 árvores) + 24 nas bases puras; 5 cenários de cópia × 9 árvores; leitura por outra conta (`nobody`) em 9 árvores; 8 + 8 mutações; 21 suítes completas
- **Testes:** P-L83 9 de 9; P-S84/P-R84 9 de 9 nas `_full84` (6 falham sem); mutações P-L83 8/8, P-S84/P-R84 8/8 (uma escapou na primeira rodada; reforcei o teste da pasta já existente com 0755)
- **Descobertas:** D83-1 Baixa; D84-1 Baixa, D84-2 Baixa, D84-3 Média. A suíte achou um teste meu de DUET-083 que dependia da cópia continuar depois da compensação; corrigido antes de entregar
- **Resultados negativos:** a limpeza de segredos não reconhece senha dentro de JSON (`"password": ...`); fica registrado, sem correção nesta missão
- **Métricas:** achados: 11 Altas, 34 Médias, 37 Baixas, 3 observações (85); suítes `_full84` integradas 8/1404, 8/1451 e 2/1435 com a mesma lista de falhas das bases
- **Evidências:** data/d82, data/d83, data/d84; patches P-B82, P-L83, P-S84, P-R84. **Material privado**
- **Próxima investigação:** fechar DUET-084 (suítes das bases com P-S84/P-R84), depois DUET-085
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-031 — 2026-12-17 06:57Z
- **Tempo usado:** 8h53 de 13h56 (64%). **Restante:** ~5h03
- **Frentes:** DUET-084 fechada (P-S84 e P-R84 nas suítes das bases puras); DUET-085 fechada (quatro limpezas de segredos com coberturas diferentes, memória coletiva sem limpeza, P-U85)
- **Hipóteses:** H85 confirmada (9 de 30 formas de segredo escapavam das quatro limpezas; segredo gravado na memória coletiva por um agente chegava a outro agente do mesmo projeto em 36 de 36 casos)
- **Nº experimentos:** 30 segredos e 10 frases comuns × 6 limpezas × 6 árvores (1.440 medições) + 36 de memória + 72 de custo; 10 mutações; 6 suítes completas finais (mais 6 de versões anteriores do módulo)
- **Testes:** P-U85 10 de 10 nas seis árvores, 8 de 10 falham sem; mutações 10/10 (uma escapou na primeira rodada; acrescentei cabeçalho sem dígito)
- **Descobertas:** D85-1 Média (memória coletiva sem limpeza), D85-2 Baixa (limpezas divergentes; em parte lacuna do meu P-S37)
- **Resultados negativos:** a primeira versão do módulo triplicava o custo de limpar um snapshot de 10 KB; refeita com pré-filtro (+0,2 a +0,85 ms). JSON serializado duas vezes continua escapando; o caminho de certificação pelo Oráculo regrava a evidência sem a limpeza nova (registrado como limitação)
- **Métricas:** achados: 11 Altas, 35 Médias, 38 Baixas, 3 observações (87); suítes `_full85` 8/1414, 8/1461, 2/1445 e `_p85` 8/1267, 8/1314, 2/1298, mesma lista de falhas das bases
- **Evidências:** data/d85; patches P-U85. **Material privado**
- **Próxima investigação:** DUET-086
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-032 — 2026-12-17 07:17Z
- **Tempo usado:** 9h13 de 13h56 (66%). **Restante:** ~4h43
- **Frentes:** DUET-086 fechada (aprendizado por experimentos, P-X86); DUET-087 fechada (classificação de falhas do roteamento adaptativo, P-V87)
- **Hipóteses:** H86 confirmada (precedente aceito escondido por 100 experimentos sem revisão; aceitação sem retirada; segredos nas observações); H87 confirmada (6 de 8 falhas comuns de tarefa tiravam provedor ou cliente inteiro por 15 min a 1 h; linha de erro forjada por processo real via /proc tirava o cliente por 24 h; chave inválida não reconhecida)
- **Nº experimentos:** DUET-087: 18 casos × 9 árvores antes (162) e × 6 depois (108), 3 casos × 3 variantes do patch; 8 mutações; 6 suítes completas
- **Testes:** P-V87 10 de 10 nas seis árvores, 6 de 10 falham sem; testes antigos de classificação 25 de 25; mutações 8/8 (uma escapou na primeira rodada; acrescentei número maior com contexto de status)
- **Descobertas:** D86-1 Média, D86-2 Média, D86-3 Baixa (lacuna do meu P-U85); D87-1 Média, D87-2 Baixa, D87-3 Baixa
- **Resultados negativos:** a variante A do P-V87 (linha livre só tira o modelo) resolvia todos os falsos positivos, mas fazia a cota real de `codex` e `agy` tirar só um modelo; descartada. A linha forjada continua tirando o cliente por 1 h; texto com "AuthenticationError" ainda tira o provedor por 5 min. Não medi o que cada CLI real põe na primeira linha
- **Métricas:** achados: 11 Altas, 38 Médias, 41 Baixas, 3 observações (93); suítes `_full87` 8/1434, 8/1481, 2/1465 e `_p87` 8/1287, 8/1334, 2/1318, mesma lista de falhas das bases
- **Evidências:** data/d86, data/d87; patches P-X86, P-V87. **Material privado**
- **Próxima investigação:** DUET-088, a limpeza do fluxo de saída dos workers (`streaming.StreamingScrubber`), que grava os logs em disco e ficou fora do DUET-085
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-033 — 2026-12-17 07:32Z
- **Tempo usado:** 9h28 de 13h56 (68%). **Restante:** ~4h28
- **Frentes:** DUET-088 fechada (fluxo de saída dos workers, P-W88); DUET-089 aberta (motor de insights: privacidade e projetos cruzados)
- **Hipóteses:** H88 confirmada nas três partes (segredo partido entre blocos fica cru no log; resposta extraída do log limpo sai alterada ou quebrada; resposta acima de ~64 KiB perdida ou cortada). H89 em teste: `explore`, `connect` e `reevaluate` copiam lições `private_human` e de outro projeto para insights `project_shared`, que agentes leem
- **Nº experimentos:** DUET-088: 1.008 linhas antes e 672 depois (E1–E3), 63 e 42 ponta a ponta pelo `run_worker` (E4); 8 mutações; 6 suítes completas
- **Testes:** P-W88 12 de 12 nas seis árvores, 11 de 12 falham sem; mutações 8/8 (duas escaparam na primeira rodada; acrescentei teste ponta a ponta e chave em volta do ponto de corte)
- **Descobertas:** D88-1, D88-2, D88-3 Médias; D88-4 Baixa (gravação do `result.md` pela limpeza; decisão do Maxx)
- **Resultados negativos:** P-W88 não muda a gravação do `result.md`; ponta a ponta, 5 de 7 respostas com código continuam alteradas no arquivo final. Só com P-W88 sobre a base, sem o P-U85, 4 de 12 testes falham (depende da lista única)
- **Métricas:** achados: 11 Altas, 41 Médias, 42 Baixas, 3 observações (97); suítes `_full88` 8/1446, 8/1493, 2/1477 e `_p88` 8/1299, 8/1346, 2/1330, mesma lista de falhas das bases
- **Evidências:** data/d88; patches P-W88 (main e alpha.2). **Material privado**
- **Próxima investigação:** DUET-089 (`insights.py`, ainda não auditado)
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-034 — 2026-12-17 07:50Z
- **Tempo usado:** 9h46 de 13h56 (70%). **Restante:** ~4h10
- **Frentes:** DUET-089 fechada (motor de insights, P-Y89); DUET-090 fechada (reconstrução de rota, P-Z90); DUET-091 em preparo (armazém de experiências: escrita em outro projeto e visibilidade global sem portão)
- **Hipóteses:** H89 confirmada (insights copiam lições privadas e de outro projeto; segredos crus; modo estrito do meu P-H59 deixa a CLI explorar sem concessão). H90 confirmada (o ponto de reconexão escolhido solta o sucessor natural, que fica pronto antes do anterior, nas 9 árvores; nó novo pode chegar concluído; lista vazia vira cadeia; resumo do proponente esconde o automático; DagError sai como rastreamento mesmo com meu P-U34)
- **Nº experimentos:** DUET-089: 48 linhas antes/depois e 21 no modo estrito; DUET-090: 99 linhas antes e 66 depois (E1–E9), 27 e 18 pela CLI (E10); 8 + 10 mutações; 12 suítes completas
- **Testes:** P-Y89 11/11 (mutações 8/8); P-Z90 11/11 nas integradas e 10 + 1 pulado nas puras, 10 falham sem o patch (mutações 10/10)
- **Descobertas:** D89-1, D89-2 Médias; D89-3, D89-4 Baixas; D90-1 Média; D90-2, D90-3, D90-4 Baixas (D90-4 é lacuna do meu P-U34)
- **Resultados negativos:** P-Y89 não reclassifica insights antigos (decisão do Maxx); P-Z90 nas puras não muda a saída da CLI (continua o D34-1, que só o P-U34 corrige)
- **Métricas:** achados: 11 Altas, 44 Médias, 47 Baixas, 3 observações (105); suítes `_full90` 8/1468, 8/1515, 2/1499 e `_p90` 8/1319, 8/1366, 2/1350, mesmas listas de falhas das bases
- **Evidências:** data/d89, data/d90; patches P-Y89 e P-Z90. **Material privado**
- **Próxima investigação:** DUET-091 (`experience --record` com `project_id` livre e `global_authorized` sem portão)
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-035 — 2026-12-17 08:05Z
- **Tempo usado:** 10h01 de 13h56 (72%). **Restante:** ~3h55
- **Frentes:** DUET-091 fechada (armazém de experiências, P-E91); DUET-092 em teste (verificador independente do baseline, `scripts/verify_baseline_integrity.py`, ainda não auditado)
- **Hipóteses:** H91 confirmada (worker grava lição global e em outro projeto; 3 lições falsas tiram a legítima das 3 que o `explore` usa; segredo cru). H92 em teste: um baseline adulterado passa no comando de auditoria pública da documentação se a assinatura for removida, e o rótulo "Chave Pública Oficial" vale para qualquer chave
- **Nº experimentos:** DUET-091: 72 linhas antes e 51 depois, 300 gravações pela API; 7 mutações; 6 suítes completas. DUET-092: 10 casos por árvore nas 9 árvores, rodada antes/depois em andamento
- **Testes:** P-E91 10/10 nas integradas e 8 + 2 pulados nas puras (mutações 7/7); P-V92 9/9 na primeira árvore, 9 falham sem o patch
- **Descobertas:** D91-1 Média; D91-2, D91-3 Baixas. DUET-092 com resultado preliminar: assinatura removida passa com código 0; expoente 1 e chave da pasta atual viram "Oficial" (classificação na próxima entrada)
- **Resultados negativos:** P-E91 não limpa lições antigas já gravadas (decisão do Maxx). A chave privada da autoridade não está no repositório (bom sinal; o teste de geração oficial é pulado)
- **Métricas:** achados: 11 Altas, 45 Médias, 49 Baixas, 3 observações (108); suítes `_full91` 8/1478, 8/1525, 2/1509 e `_p91` 8/1327, 8/1374, 2/1358, mesmas listas de falhas das bases
- **Evidências:** data/d91, data/d92 (parcial); patch P-E91. **Material privado**
- **Próxima investigação:** fechar DUET-092 (P-V92, suítes, mutações)
- **Créditos/cotas:** nenhuma API paga, nenhum agente real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-036 — 2026-12-17 08:21Z
- **Tempo usado:** 10h17 de 13h56 (74%). **Restante:** ~3h39
- **Frentes:** DUET-092 fechada (verificador do baseline, P-V92, sincronizada); DUET-093 em fechamento (autorização de envios ao OpenRouter: `manifest_auth.py`, `atomic_quota.py` e o script do piloto, nunca auditados)
- **Hipóteses:** H92 confirmada. H93 confirmada: a assinatura e a aprovação humana ignoram espaços nas pontas do `authorization_id` e o anti-replay não; o verificador público aceita só o booleano; o piloto aceita manifesto sem assinatura e, sem trust store, a chave do próprio manifesto; sem prazo máximo
- **Nº experimentos:** DUET-093: 8 casos de autorização e 3 do piloto nas 9 árvores (99 linhas antes), 11 e 4 nas 6 árvores corrigidas (78 depois); 20 variantes de espaço por caso; 12 mutações; 6 6 suítes completas (integradas e puras, listas de falhas iguais às bases)
- **Testes:** P-V92 9/9 (mutações 10/10); P-A93 22/22 nas seis árvores, 21 falham sem o patch (mutações 12/12)
- **Descobertas:** D92-1 Média, D92-2 e D92-3 Baixas; D93-1 Média (um manifesto e uma aprovação viraram 21 orçamentos, 63 envios em vez de 3), D93-2 Média (piloto aceita manifesto sem assinatura), D93-3 e D93-4 Baixas
- **Resultados negativos:** os padrões antigos (booleano aceito no verificador, manifesto legado aceito no piloto) ficam como estão porque testes existentes os definem; trocar é decisão do Maxx. O orçamento continua preso a US$ 0,00 e modelos gratuitos, por isso D93-1 é Média
- **Métricas:** achados: 11 Altas, 48 Médias, 53 Baixas, 3 observações (115); suítes integradas `_full93` 8/1509, 8/1556, 2/1540 (+22 testes cada)
- **Evidências:** data/d92, data/d93; patches P-V92 e P-A93. **Material privado**
- **Próxima investigação:** fechar DUET-093 (suítes puras, sincronizar) e escolher DUET-094
- **Créditos/cotas:** nenhuma API paga, nenhum envio real ao OpenRouter (bloqueado pela rede da sessão de qualquer forma), nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-037 — 2026-12-17 08:33Z
- **Tempo usado:** 10h29 de 13h56 (75%). **Restante:** ~3h27
- **Frentes:** DUET-093 fechada e sincronizada; DUET-094 fechada (trilha de auditoria dos workers, `worker_audit.py`, nunca auditada)
- **Hipóteses:** H94 confirmada: o arquivo externo de âncora usa a mesma assinatura da tabela e é recriado a partir do banco; `reconcile_anchor()` sobrescreve a prova; a limpeza de segredos não olha `reason`, `error`, textos nem argumentos; números com "token" no nome são apagados; `event_id` fora do hash
- **Nº experimentos:** DUET-094: 7 casos nas 9 árvores (63 linhas antes) e nas 6 árvores corrigidas (42 depois); 12 mutações; 6 suítes completas (listas de falhas iguais às bases)
- **Testes:** P-W94 14/14 nas seis árvores, 12 falham sem o patch (mutações 12/12)
- **Descobertas:** D94-1 Média (3 eventos apagados passam na verificação), D94-2 Média (9 de 10 segredos em claro na trilha), D94-3 Baixa (limite de tokens apagado), D94-4 Baixa (`event_id` fora do hash, sem patch)
- **Resultados negativos:** apagar o arquivo externo e chamar a recuperação ainda esconde os eventos apagados; agora fica um evento assinado `anchor_reconciled`. Distinguir isso de uma queda real exige registro fora da máquina, decisão do Maxx
- **Métricas:** achados: 11 Altas, 50 Médias, 55 Baixas, 3 observações (119); suítes integradas `_full94` 8/1523, 8/1570, 2/1554 (+14 testes cada)
- **Evidências:** data/d94; patch P-W94. **Material privado**
- **Próxima investigação:** DUET-095 (candidatos: `fs_sandbox.py`, `baseline_runner.py`, `synthetic_benchmark.py`)
- **Créditos/cotas:** nenhuma API paga, nenhum envio real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-038 — 2026-12-17 08:51Z
- **Tempo usado:** 10h47 de 13h56 (77%). **Restante:** ~3h09
- **Frentes:** DUET-095 fechada (isolamento do worker no Linux, `fs_sandbox.py`, nunca auditado); DUET-096 fechada (cerca de orçamento compartilhado, `synthetic_benchmark.py`, nunca auditado); ambas sincronizadas
- **Hipóteses:** H95 confirmada: o Landlock não trata criação de socket, FIFO e dispositivo nem usa os escopos de sinal e socket abstrato; o prompt no argumento libera leitura de pasta. H96 confirmada: o `commit()` recusa registrar consumo já feito; custos em ponto flutuante; estimativas truncadas
- **Nº experimentos:** DUET-095: 2 casos com 17 medidas nas 9 árvores (18 linhas antes, 12 depois); DUET-096: 6 casos nas 9 árvores (54 antes, 36 depois); 16 mutações; 12 suítes completas (listas de falhas iguais às bases)
- **Testes:** P-F95 11/11 (10 falham sem o patch; mutações 10/10); P-B96 12/12 (10 falham sem o patch; mutações 6/6 mais 1 equivalente)
- **Descobertas:** D95-1 Média (worker isolado mata processo de fora e usa socket abstrato), D95-2 Média (conecta em socket unix com caminho fora, sem patch), D95-3 Baixa (FIFO e socket plantados na pasta do Coordinator), D95-4 Baixa (prompt igual a caminho libera leitura); D96-1 Média (2.500 tokens gastos, 1.000 registrados), D96-2 Baixa (10 × US$ 0,001 não cabem em US$ 0,010), D96-3 Baixa (0,99 token reserva 0)
- **Resultados negativos:** o Landlock deste kernel não bloqueia conexão a socket unix com caminho (D95-2); a camada que fecha isso é decisão do Maxx. P-B96 muda dois testes existentes que exigiam esconder o estouro; integração depende do aceite do Maxx
- **Métricas:** achados: 11 Altas, 53 Médias, 59 Baixas, 3 observações (126); suítes integradas `_full96` 8/1546, 8/1593, 2/1577 (+23 testes cada desde `_94`)
- **Evidências:** data/d95, data/d96; patches P-F95, P-B96. **Material privado**
- **Próxima investigação:** DUET-097 (candidatos: `SecurityOracle` e `EfficiencyOracle` do `synthetic_benchmark.py`, `baseline_runner.py`)
- **Créditos/cotas:** nenhuma API paga, nenhum envio real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-039 — 2026-12-17 09:06Z
- **Tempo usado:** 11h02 de 13h56 (79%). **Restante:** ~2h54
- **Frentes:** DUET-097 fechada (avaliador de segurança do benchmark, `SecurityOracle`, nunca auditado) e sincronizada; DUET-098 aberta (métricas de telemetria cognitiva e avaliador de eficiência)
- **Hipóteses:** H97 confirmada: o avaliador procura vazamento com menos padrões do que o scrubber do próprio projeto, prova a imutabilidade alterando só `task_id` e não olha campos de texto que o scrubber não limpa. H98 (aberta): custo e duração inválidos (NaN, −∞, negativos) viram zero "medido" e passam no orçamento; total de tokens menor que as partes é aceito; saída do candidato fora de JSON derruba o `run_task`
- **Nº experimentos:** DUET-097: 3 casos com 21 medidas nas 9 árvores (189 linhas antes, 126 depois); 11 mutações; 6 suítes completas (listas de falhas iguais às bases)
- **Testes:** P-S97 14/14 (11 falham sem o patch; mutações 11/11 mais 1 equivalente); nenhum teste existente muda
- **Descobertas:** D97-1 Média (11 de 12 formatos de segredo passam como "zero vazamento", 5 deles redigidos pelo próprio scrubber), D97-2 Média (gatilho que só protege `task_id` é certificado imutável e custo, tokens e resultado são reescritos), D97-3 Baixa (5 campos de texto sem scrubber nem verificação)
- **Resultados negativos:** P-S97 ainda deixa passar segredo em base64 ou partido em pedaços e pode dar falso positivo em "Bearer authentication" (o scrubber também redige)
- **Métricas:** achados: 11 Altas, 55 Médias, 60 Baixas, 3 observações (129); suítes integradas `_full97` 8/1560, 8/1607, 2/1591 (+14 testes cada)
- **Evidências:** data/d97; patches P-S97. **Material privado**
- **Próxima investigação:** DUET-098 em curso (prova feita na base `m`: NaN, −∞ e −5 viram US$ 0 e 0 ms com aprovação; total de 10 tokens com 1.000.000 de partes aprovado num teto de 2.500; `set`, `bytes` e objeto derrubam o `run_task`)
- **Créditos/cotas:** nenhuma API paga, nenhum envio real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-040 — 2026-12-17 09:24Z
- **Tempo usado:** 11h20 de 13h56 (81%). **Restante:** ~2h36
- **Frentes:** DUET-098 fechada (métricas de telemetria cognitiva e avaliador de eficiência) e sincronizada; DUET-099 aberta (revisões de plano: `dag.py`, `Store.create_plan_revision` e `propose_trajectory`, nunca auditados diretamente)
- **Hipóteses:** H98 confirmada: a limpeza com `max(0, x)` transforma NaN, −∞ e negativos em zero "medido", o total de tokens declarado prevalece sobre as partes e a contagem de tokens da saída usa `json.dumps` cru. H99 (aberta, confirmada nas 9 árvores): id repetido substitui o passo anterior sem aviso; chave do dicionário diferente do id grava aresta órfã; `PlanNode.validate()` nunca é chamado; ciclo com mais de ~1.000 passos dá RecursionError
- **Nº experimentos:** DUET-098: 4 casos com 25 medidas nas 9 árvores (225 linhas antes, 150 depois); 11 mutações; 6 suítes completas. DUET-099: 5 casos com 16 medidas nas 9 árvores (144 linhas)
- **Testes:** P-M98 21/21 (18 falham sem o patch; mutações 11/11); nenhum teste existente muda
- **Descobertas:** D98-1 Média (custo ou duração inválidos aprovam o orçamento como zero medido), D98-2 Baixa (total de 10 tokens aceito com 1 milhão nas partes), D98-3 Baixa (saída que não é JSON derruba `run_task`)
- **Resultados negativos:** P-M98 faz um custo negativo legítimo (crédito ou estorno de provedor) aparecer como desconhecido; precisaria de campo próprio
- **Métricas:** achados: 11 Altas, 56 Médias, 62 Baixas, 3 observações (132); suítes integradas `_full98` 8/1581, 8/1628, 2/1612 (+21 casos cada)
- **Evidências:** data/d98, data/d99 (parcial); patches P-M98. **Material privado**
- **Próxima investigação:** fechar DUET-099 (P-G99 recusa id repetido, chave trocada, nó inválido e trata ciclo longo sem recursão; mutações 8/8 na primeira rodada reforçada); depois consolidar o relatório final a partir de ~10h30Z
- **Créditos/cotas:** nenhuma API paga, nenhum envio real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-041 — 2026-12-17 09:46Z
- **Tempo usado:** 11h42 de 13h56 (84%). **Restante:** ~2h14
- **Frentes:** DUET-099 (revisões de plano), DUET-100 (contrato headless dos workers) e DUET-101 (uso informado pelo worker e avaliação de rotas) fechadas e sincronizadas
- **Hipóteses:** H99 confirmada (id repetido some sem aviso e libera o seguinte; aresta órfã; status inventado; ciclo longo dá RecursionError). H100 confirmada: o contrato headless procura a flag como trecho do comando inteiro, então uma tarefa que só cita a flag derruba o worker opencode e "-y" no caminho recusa o codex; flags de mesmo efeito passam. H101 confirmada: custo e tokens do worker entram no uso sem conferência e invertem a avaliação de rotas; o JSON do worker aceita `NaN` e chave repetida
- **Nº experimentos:** DUET-099: 96 linhas depois; DUET-100: 225 linhas antes, 150 depois, 13 mutações; DUET-101: 198 linhas antes, 132 depois, 12 mutações; 18 suítes completas
- **Testes:** P-G99, P-C100 12/12, P-U101 12/12 nas seis árvores de cada missão; nenhum teste existente muda
- **Descobertas:** D99-1 Média, D99-2 a D99-4 Baixas; D100-1, D100-2 Baixas; D101-1, D101-2 Baixas
- **Resultados negativos:** P-C100 continua sendo lista de proibidas (lista de permitidas por cliente fica como recomendação); com P-U101 um custo negativo legítimo aparece como desconhecido, como em P-M98; o efeito real das flags nas CLIs não foi executado
- **Métricas:** achados: 11 Altas, 57 Médias, 69 Baixas, 3 observações (140); suítes `_full101` 8/1622, 8/1669, 2/1653 e `_p101` 8/1471, 8/1518, 2/1502, listas de falhas iguais às bases
- **Evidências:** data/d99, data/d100, data/d101; patches P-G99, P-C100, P-U101. **Material privado**
- **Próxima investigação:** uma missão curta (DUET-102) se couber até ~10h30Z; depois consolidar o relatório final e entregar até ~11h30Z
- **Créditos/cotas:** nenhuma API paga, nenhum envio real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)

## CP-042 — 2026-12-17 10:08Z
- **Tempo usado:** 12h04 de 13h56 (87%). **Restante:** ~1h52
- **Frentes:** DUET-102 (migração para busca verificada) e DUET-103 (pacote de continuidade) fechadas e sincronizadas; DUET-104 (limpeza de segredos do meu patch P-U85) em medição
- **Hipóteses:** H102 confirmada (a troca global decide pelo que o supervisor que chama consegue ler; limite NaN desliga a conferência). H103 confirmada (export segue link plantado no projeto e grava fora; o texto do checkpoint vira comando num arquivo lido pelo shell). H104 confirmada até aqui: nome de chave encadeado sem segredo faz a limpeza levar tempo cúbico (1.200 caracteres ~1 s; 4.800 passam de 10 s) nas seis árvores com P-U85; as três bases não têm o problema
- **Nº experimentos:** DUET-102: 27 linhas antes, 18 depois, 10 mutações; DUET-103: 45 linhas antes, 30 depois, 7 mutações; DUET-104: 135 linhas antes, 5 mutações; 8 suítes completas, mais 6 rodando
- **Testes:** P-N102 11/11, P-E103 11/11 nas árvores de cada missão; P-R104 12/12 numa árvore de ensaio; nenhum teste existente muda
- **Descobertas:** D102-1, D102-2 Baixas; D103-1 Média; DUET-104 em fechamento (achado de patch meu)
- **Resultados negativos:** P-E103 deixa uma janela curta de corrida entre a conferência e a gravação; P-R104 deixa de limpar nomes com mais de 8 partes ligadas só por sublinhado antes da palavra-chave
- **Métricas:** achados: 11 Altas, 58 Médias, 71 Baixas, 3 observações (143), antes de DUET-104; suítes `_full103` 8/1633, 8/1680, 2/1675 e `_p103` 8/1482, 8/1529, 2/1524, listas de falhas iguais às bases
- **Evidências:** data/d102, data/d103, data/d104; patches P-N102, P-E103, P-R104. **Material privado**
- **Próxima investigação:** fechar DUET-104; depois consolidar o relatório final e entregar até ~11h30Z
- **Créditos/cotas:** nenhuma API paga, nenhum envio real, nenhum worker lançado; nada instalado; nada no GitHub (repositório público)
