# VERITAS EXTERNA 001 · Relatório final da auditoria independente do AI Coordinator

> **Publicação autorizada.** Este relatório descreve falhas de segurança que ainda não têm correção em main nem em alpha.2 (D16, D20-1, D42, D46, D48-3 e quase todos os achados de segurança de D59 em diante). Em 2026-12-17 o Maxx autorizou publicar o relatório e o pacote completo nesta branch de pesquisa, com o repositório ainda público, para que as falhas sejam corrigidas. Nenhuma chave real está no pacote: todas as chaves e tokens dos testes e dados são inventados. Nada foi alterado na main.

Campanha: 2026-12-16 22:04Z a 2026-12-17 12:00Z (13h56); relatório fechado em 2026-12-17 às 10h20Z, com 12h16 usadas. Missões DUET-014 a DUET-104 (não existe DUET-024). Checkpoints em `CHECKPOINTS.md`; cada missão em detalhe em `RELATORIO_MISSOES.md`; matriz em `MATRIZ_12D.md`.

**Bases auditadas:** main 66b1190 · alpha.2 89f3b4f · árvore do PROBATIO 002 (main + I1-verified + I2-migration + D-reconcile-v2). **Ausentes durante toda a campanha:** a candidata consolidada (2e02837 / c98eb4e) e a alpha.3. Nada aqui declara compatibilidade com elas, e nenhum resultado de main ou alpha.2 vale como validação da candidata.

## Níveis de evidência usados

| Sigla | Significa | Houve? |
|---|---|---|
| D | leitura de código e documentação | sim |
| S | simulação (modelo do comportamento, sem o código real ou com carga sintética) | sim |
| F | medição física: o código real rodando em processos reais do SO nesta nuvem (Linux, Python 3.13.18), sem agentes de IA | sim, a maior parte |
| R | agentes de IA reais (Claude Code, Codex, OpenCode) executando trabalho | **não** (sem cota autorizada; nenhuma chamada a modelo foi feita) |
| VI | validação integrada local: árvores de pesquisa com várias correções juntas, suítes completas | sim |
| AP | revisão da própria autoria: ataque a um patch que eu mesmo escrevi | sim; não conta como auditoria independente |
| AI | auditoria independente por terceiros | **não** |
| H | homologação | **não** |

Toda conclusão abaixo traz o nível entre colchetes. Nenhuma passa de VI.

---

## 1. Resumo executivo

1. **Foram 90 missões, 144 achados, 0 Críticos confirmados, 11 Altos.** Por gravidade: 11 Altas, 59 Médias, 71 Baixas e 3 observações. Dez desses achados são de patches meus (D33-1, D38-1, D51-1, D59-1, D59-2, D60-1, D78-1, D80-1, D86-3, D104-1) e outros quatro vêm de lacunas minhas (D85-2 em P-S37, D89-2 em P-H59, D89-4 em P-U85, D90-4 em P-U34); todos já foram corrigidos dentro da campanha. D16 vira **Crítico** se o worker tiver shell com escrita na mesma conta do SO; os launchers padrão não dão isso, mas uma sessão de IA coordenadora com shell dá. [F]
2. **As falhas mais graves estão em autoridade e identidade.** Um worker com a mesma conta do SO assume autoridade humana (8 de 9 ataques em DUET-016). O MCP não sabe quem chama (D20-1). Um worker confinado lê a chave do supervisor através do broker (D42-1, 311–431 leituras fora da área permitida por corrida). [F]
3. **A memória coletiva aceita identidade forjada.** O forjador fez a base servir 897 respostas erradas como conhecidas (D15). O gateway com o coordenador como único escritor (decisão do Maxx) zera isso em protótipo: 0 aceitações do forjador e, com quórum 2, 0 respostas erradas. Ainda é protótipo fora do Core. [F]
4. **O estado das execuções e as compensações externas tinham falhas de integridade.** Na corrida real, 62% (main) e 12% (alpha.2) das execuções canceladas viravam outro estado (D14). As compensações duplicavam e regrediam o estado (D17-1/2/3). Com as correções, deu 0 de 300 e 0 duplicatas, reproduzido com sementes novas. [F, VI]
5. **Integração das correções.** Juntei 16 correções em main e em alpha.2, 20 na árvore do PROBATIO 002 e, por cima, as de estabilidade e autoridade (P-D57, P-D57.1, P-E63, P-H59, P-H60, P-H60.1, P-H65, P-H66, P-I68, P-R69, P-F70, P-D71, P-L72). As suítes completas não mudam de resultado: são sempre as mesmas 8 falhas de ambiente em main e alpha.2 e as mesmas 2 no PROBATIO. Qualquer ordem de aplicação dá a mesma árvore, com 2 ou 3 restrições de texto. [VI]
6. **O que continua aberto mesmo com tudo integrado:**
   - Na mesma conta do SO, a autoridade humana só fecha com contas separadas. O modo estrito com concessão assinada (P-H59/H60) fecha 8 de 13 ataques sozinho e 13 de 13 com contas separadas.
   - O gateway de memória é um protótipo.
   - Não houve medição de tokens reais nem agentes reais.
   - Windows e macOS não foram testados. [VI]
7. **Desempenho.** O comando da CLI custa 5× um script nativo equivalente (era 6–7×) [F]. Quase todo o resto é importação de módulos do próprio pacote. Dentro do servidor MCP, o mesmo fluxo leva ~11,5 ms. Na árvore integrada, o import de storage caiu de 110–137 ms para 35–38 ms; criar os subsistemas sob demanda não ganharia nada mensurável (DUET-077).
8. **Nada foi homologado e nada foi integrado ao Core local.** Todos os patches são propostas isoladas com testes reproduzíveis e precisam de revisão independente.

## 2. Matriz das 12 dimensões

Estado da base, efeito das correções e nível de evidência. A matriz completa, com números e pendências por linha, está em `MATRIZ_12D.md`.

| # | Dimensão | Base (main / alpha.2) | Com as correções (VI) | Achados principais | Nível mais forte |
|---|---|---|---|---|---|
| 1 | Correções estruturais | execução terminal reabre; cancelamento sobrescrito em 62% / 12%; o mesmo id de invariante noutra tarefa apaga o portão da primeira; passo de plano com id repetido some sem aviso e libera o seguinte | 0 de 300 sobrescritas, 3 rodadas; invariante não muda de tarefa sem token; 0 de 7 planos mal formados gravados | D14 Alta; D17-1/2/3 Altas; D40-1, D68-2, D99-1 Médias; D70-3, D72-2, D99-2, D99-3, D99-4, D101-2 Baixas | F, VI |
| 2 | Segurança | worker vira humano (8/9); chave do supervisor lida pelo broker; credenciais cruas (7 de 8 tipos); memória presa de 400 MiB; log da saída dos workers com 16 de 30 segredos crus; baseline adulterado e sem assinatura passa na auditoria pública da documentação com código 0; worker isolado manda sinais a processos de fora e conecta em sockets de fora; o avaliador de segurança do benchmark aprova 11 de 12 formatos de segredo e um gatilho que só protege uma coluna | leituras fora, memória presa e credenciais cruas: 0; log dos workers 0 de 30 com resposta intacta; modo estrito opcional fecha 8 de 13 ataques sozinho e 13 de 13 com contas separadas; com P-V92 o comando da documentação reprova o baseline sem assinatura oficial; com P-A93 um manifesto assinado não vira mais vários orçamentos de envio; com P-W94 apagar o fim da trilha de auditoria não passa mais pela recuperação e 0 de 10 segredos ficam em claro; com P-F95 o worker isolado não manda mais sinais a processos de fora nem planta FIFOs e sockets fora da pasta; com P-S97 o avaliador de segurança do benchmark pega 12 de 12 formatos de segredo e reprova gatilho parcial; com P-E103 o export do usuário não segue mais link plantado no projeto (0 de 4 escritas fora) | D16 Alta (Crítica com shell); D20-1, D42-1, D69-1 Altas; D37-2, D42-2/4, D46-1/2/3, D48-3, D68-1, D70-1, D70-2, D72-1, D81-1, D84-3, D85-1, D88-1, D88-2, D88-3, D89-2, D92-1, D93-1, D93-2, D94-1, D94-2, D95-1, D95-2, D97-1, D97-2, D103-1 Médias; D71-1, D72-3, D80-1, D81-2, D82-1, D82-2, D83-1, D84-1, D84-2, D85-2, D88-4, D89-4, D91-3, D92-2, D92-3, D93-3, D93-4, D94-4, D95-3, D95-4, D97-3, D100-2 Baixas; D65-1, D66-1 Baixas | F, VI |
| 3 | Estabilidade | 64 processos sem perda e SIGKILL sem dano (positivo); banco danificado é usado sem aviso em ~40–60% dos danos; letra trocada no texto de uma tarefa passa sem aviso (60 de 60); ritmo cai 58–66% em 4 min de carga mista | 100% dos danos de página recusados com um erro só; 0 erros crus em 150 ensaios; com P-K79 (opcional), 120 de 120 letras trocadas detectadas; ritmo −4% a +5%; com P-R104 a limpeza de segredos leva até 0,07 s com 4.800 caracteres hostis (antes, mais de 10 s) | D48-1, D57-1, D104-1 Médias; D100-1 Baixa | F, VI |
| 4 | Eficiência computacional | CLI 6–7× o nativo; ~70% é importação | 5× o nativo; −10% a −21% por comando com P-E63 e mais −8 a −20 ms com P-L75; busca rara de 148 ms para 57–81 ms | D21-1/2, D53-1, D63-1 Baixas; D39-2 Média | F |
| 5 | MCP independente | sem identidade; erros sem motivo; a ponte da alpha.2 perde os códigos | erros com motivo; texto −27% a −30%; portão por concessão opcional | D20-1 Alta; D37-1/3 Médias; D50, D60-1 (própria), D65-1 Baixas | F |
| 6 | Modularidade | `__init__` importa tudo; `storage.py` ligado a 12 subsistemas; núcleo de memória isolado (positivo) | memória carrega com custo 4× menor | D32-1, D51-1 (própria), D51-2 Baixas | D, F |
| 7 | Compatibilidade | 3.12 = 3.13; 3.11 sem incompatibilidade em ~52% dos testes | todas as correções juntas: 0 testes pioram no 3.11 (parte sem `cryptography`), 3.12 e 3.13 nas três famílias (DUET-078); ordem de aplicação livre com 2–3 restrições | D78-1 (teste meu, corrigido) | VI |
| 8 | Memória coletiva | forjador serve 897 respostas erradas; 1.000 entradas escondem um fato; insights copiam lições privadas do humano para todos os agentes do projeto (9 de 9 árvores); lição global gravada pelo worker vira a 1ª resposta em outros projetos (9 de 9) | gateway: 0 do forjador; quórum 2: 0 erradas; buscas corrigidas, 0 diferenças em 12.600 consultas de controle; insights herdam a visibilidade mais restrita, agente vê 0; worker não grava, legítima volta a 1º; com P-N102 a troca para busca verificada conta todos os projetos e as privadas | D15, D25-1 Altas; D39-1, D54-1, D85-1, D89-1, D91-1 Médias; D30-1, D39-3, D89-3, D91-2, D102-1, D102-2 Baixas | F, VI |
| 9 | Eficiência de tokens | contabilidade vê 1,7% dos tokens do laço de teste do Claude e nada do Codex; bootstrap esconde tarefas e gera até 49 duplicatas; a cerca de orçamento compartilhado deixa sumir da conta o gasto acima do teto (2.500 tokens gastos, 1.000 registrados); custo ou duração `NaN`, `-inf` ou negativos viram "zero medido" e aprovam o orçamento, e um total de 10 tokens é aceito com 1 milhão nas partes | contabilidade por provedor; 0 duplicatas até 58 tarefas ativas; saída −27% a −30%; com P-B96 todo consumo real fica registrado e o estouro é sinalizado; com P-M98 métrica inválida vira desconhecida e é recusada (0 de 11 casos aprovados); com P-U101 custo e tokens inválidos informados pelo worker saem do uso e a avaliação de rotas põe o honesto em primeiro | D29-1 Alta; D26-1, D33-1 (própria), D37-1 Médias; D49-1/2, D94-3, D96-2, D96-3 Baixas; D96-1 Média; D98-1 Média; D98-2, D98-3, D101-1 Baixas | F (bytes e estimativa), S para o agente |
| 10 | Inteligência adaptativa | `reserve_after` deixa 9 a 14 pesadas sem começar; 100 experimentos sem revisão escondem o precedente aceito pelo humano, que não pode ser retirado; texto comum de falha ("pytest: 401 passed") tira o provedor ou o cliente inteiro do roteamento por até 1 h, e uma linha forjada, por 24 h; rota alternativa com ponto de reconexão escolhido solta o passo seguinte, que fica pronto antes do anterior (9 de 9 árvores) | espera da pesada limitada (559–562 ms em processos reais); precedente revisado achado em 72 de 72 buscas e rejeição humana retira (P-X86); texto comum tira só o modelo ou fica no máximo 5 min, linha forjada no máximo 1 h (P-V87); rota alternativa mantém os sucessores atrás da rota nova e o resumo conta o que muda (P-Z90) | D18-1, D38-1 (própria), D86-1, D86-2, D87-1, D90-1 Médias; D38-2, D86-3 (própria), D87-2, D87-3, D90-2, D90-3 Baixas | S, depois F; VI |
| 11 | Processamento distribuído | compensações duplicam (100% em S2/S4); `resume` em outro contêiner mata worker vivo (15 de 15) | 0 duplicatas; 0 de 20 entre contêineres | D17-1/2/3 Altas; D17-4/5/6/7, D40-1, D52-1 Médias | F (destino simulado) |
| 12 | Facilidade de uso | traceback de 787–1.589 caracteres sem limpar segredos; SKILL.md não diz o formato do checkpoint | JSON curto e limpo (−89% a −95%); erro cita o campo | D34-1 Média; D34-2, D47-1/2, D90-4 Baixas | F; agente por roteiro |

## 3. Descobertas positivas

- **Escrita concorrente correta.** 64 processos no mesmo banco sem nenhuma perda. SIGKILL no meio de transações não deixou dano em 5 corridas (DUET-035). [F]
- **A caixa de correio do broker resiste a link simbólico e hard link.** A gravação desce por descritores a partir da raiz fixada (DUET-043, hipótese de ataque descartada). [F]
- **O núcleo de memória (`knowledge.py`) é isolado** dos outros subsistemas (DUET-032). [D, F]
- **O contexto de retomada é limitado por projeto** e não vaza tarefas de outro projeto. [F]
- **O confinamento Landlock funciona no acesso direto.** O worker confinado não lê `auth/supervisor.key` sozinho; o vazamento só acontece pelo broker (DUET-042, controle negativo). [F]
- **O servidor MCP mantém o fluxo em ~11,5 ms** porque o processo fica vivo (DUET-021). [F]
- **As correções convivem.** Nenhuma regressão nas suítes das três árvores; os testes de cada correção passam juntos (DUET-053/054/064). Os seis ataques de autoridade de DUET-068 a 073, repetidos nas três árvores finais com tudo junto, dão o mesmo resultado que cada correção deu sozinha: 18 de 18 (DUET-076). [VI]
- **O ciclo de importação existente não falha na carga.** Ele é quebrado por uma importação dentro de função (DUET-032, resultado negativo). [D]

## 4. Descobertas negativas

As Altas, com o nível de evidência:

| Achado | O que acontece | Nível | Correção proposta |
|---|---|---|---|
| D14 | máquina de estados aceita reabrir execução terminal e trocar o resultado depois do cancelamento | F | P-A1 + P-A1.1 |
| D15 | identidade forjada faz a memória servir respostas erradas como conhecidas (897) | F | gateway (protótipo m15b) |
| D16 | worker com a mesma conta do SO assume autoridade humana (8 de 9) | F | contas separadas + P-H59 (opcional) |
| D17-1/2/3 | compensação reenviada a cada tentativa; reconciliadores concorrentes duplicam (12–37 por 120); ACK atrasado reverte COMPENSATED | F | P-D17 + P-D41 (árvore do PROBATIO) |
| D20-1 | MCP sem identidade de quem chama | F | P-H60 + P-H60.1 + P-H65 (opcional) |
| D25-1 | 100 versões antigas fazem um conflito virar "verificado"; um agente esconde um fato com 1.000 entradas | F | P-M25, P-M39, P-M45 |
| D29-1 | bootstrap esconde tarefas acima de 8; até 49 duplicatas em 60 sessões | F | P-C29 + P-C29.1 |
| D42-1 | worker confinado lê a chave do supervisor pelo broker trocando o caminho depois da validação | F | P-S42 |
| D69-1 | `dag-revision --set` troca o plano ativo sem proposta, aprovação, invariante, token nem concessão, também no modo estrito (worker troca o plano 2 de 2 em todas as 6 árvores testadas) | F, VI | P-R69 |

As Médias e Baixas, uma linha cada, estão em `data/findings_index_auto.tsv` (D17–D54) e nas seções das missões DUET-057 a DUET-066 (D57-1 a D66-1). **Achados depois de D57:**
- D57-1 Média: banco danificado aberto e usado sem aviso.
- D59-1 Média (minha): a concessão por projeto não funcionava no `focus`.
- D59-2 Baixa (minha): 118 ms por verificação com 1.000 revogações.
- D60-1 Baixa (minha): o uso era contado antes da validação.
- D63-1 Baixa: 27–29 ms de importação desnecessária por comando.
- D65-1 Baixa: uma delegação que falha antes de qualquer worker gasta o uso da concessão.
- D66-1 Baixa: uma proposta aprovada podia ser ativada por qualquer processo, inclusive por um worker.
- D68-1 Média: o worker rebaixa ou troca a definição de um invariante obrigatório e a ativação passa sem o token administrativo que o código exige para desligar essa verificação (6 de 6 ativações indevidas nas bases; 0 com P-I68).
- D68-2 Média: o id do invariante é global; o mesmo nome noutra tarefa apaga o portão da primeira, mesmo sem má intenção.
- D68-3 observação: invariante sem prova (o padrão) confia em quem relata a avaliação.
- D70-1 Média: o worker reescreve o plano de voo da própria tarefa (tira a verificação de pouso, amplia caminhos, sobe o orçamento) e o coordenador conclui confiando nele (12 de 12 ataques aceitos nas bases; 0 com P-F70 quando o papel é declarado).
- D70-2 Média: o worker aprova a própria verificação de pouso e conclui a tarefa sem o coordenador.
- D70-3 Baixa: `allowed_paths: ["/"]` bloqueia todos os caminhos (falha para o lado seguro); P-P81 corrige.
- D81-1 Média: com plano de voo relativo (`"."`, `"src"`), o caminho é resolvido pelo diretório de quem registra o passo; acesso fora do projeto passou sem aviso em 12 de 12 tentativas, nas seis árvores (0 com P-P81).
- D81-2 Baixa: passo relativo correto registrado de fora do projeto bloqueia a tarefa (falha para o lado seguro; P-P81 corrige).
- D82-1 Baixa: com plano de voo, o livro de recursos aceita arquivo fora dos caminhos permitidos, e a compensação normal o apaga ou sobrescreve (só pela API hoje; P-B82 corrige).
- D82-2 Baixa: a cópia de MODIFY é escrita antes de ser conferida com o `pre_hash`, e o `pre_hash` informado não é conferido com o disco (P-B82 corrige).
- D83-1 Baixa: a compensação de arquivo segue link simbólico plantado pelo worker depois do registro e apaga ou sobrescreve arquivo fora do projeto quando só a intenção foi registrada (só pela API hoje; P-L83 corrige).
- D84-1 Baixa: a limpeza de segredos mutila a cópia de segurança informada como texto; nas bases a compensação grava o arquivo estragado (P-S84 corrige).
- D84-2 Baixa: a cópia automática guarda o arquivo inteiro, cru, e nunca é apagada (P-S84 apaga depois da compensação).
- D84-3 Média: a pasta do coordenador nasce 0755 e o banco 0644; outra conta do computador lê tarefas, memória e cópias quando a pasta pessoal permite (P-R84 corrige).
- D85-1 Média: a memória coletiva grava conteúdo, contexto e evidência sem limpar segredos e entrega a entrada a todo agente do projeto (36 de 36 nas seis árvores; P-U85 corrige).
- D85-2 Baixa: quatro limpezas de segredos com listas diferentes; 9 de 30 formas comuns escapam de todas, e o meu P-S37 ainda deixa 16 de 30 (P-U85 corrige).
- D86-1 Média: qualquer agente do projeto esconde os precedentes que o humano aceitou gravando 100 experimentos sem revisão (nove árvores; P-X86 corrige).
- D86-2 Média: uma aceitação humana de experimento não pode ser retirada; o experimento rejeitado continua servido como "revisado por humano" (nove árvores; P-X86 corrige pela rejeição).
- D86-3 Baixa (lacuna do meu P-U85): observações, referências e motivos de revisão dos experimentos ficam fora da limpeza de segredos (6 de 6 nas nove árvores; P-X86 corrige).
- D87-1 Média: a classificação de falhas do roteamento acha "401", "429" e "404" dentro de qualquer texto; 6 de 8 falhas comuns de tarefa tiram o provedor ou o cliente inteiro por 15 min a 1 h (nove árvores; P-V87 corrige ou limita a 5 min).
- D87-2 Baixa (família D16): código na mesma conta do SO escreve no stdout do CLI uma linha de erro com Retry-After e tira o cliente por 24 h (medido com processos reais por /proc; P-V87 limita a 1 h).
- D87-3 Baixa: "Invalid API key · Please run /login" não era reconhecida como autenticação (P-V87 corrige).
- D88-1 Média: o log da saída dos workers guarda 16 de 30 segredos crus (19 com blocos pequenos), porque a limpeza roda bloco a bloco e o segredo partido na fronteira escapa; o módulo promete o contrário e o DUET-085 não o cobriu (nove árvores; P-W88: 30 de 30 removidos).
- D88-2 Média: a resposta do worker é extraída da saída já limpa para log; 6 de 10 respostas com código saem alteradas e 2 de 10 respostas JSON quebram, e a tarefa falha sem erro do worker (P-W88: 20 de 20 iguais).
- D88-3 Média: resposta acima de ~64 KiB some (JSON do `claude`) ou é cortada em silêncio e aceita (texto do `agy`); ponta a ponta, 3 de 7 tarefas falham nas nove árvores (P-W88: 7 de 7 concluídas, até 2 milhões de caracteres inteiros, acima de 8 milhões falha com aviso).
- D88-4 Baixa (decisão do Maxx): o `result.md` é gravado pela limpeza de segredos, que já altera 3 de 5 respostas com código nas bases (`token = ...`, `password: str)`, `senha: abra`); com o meu P-U85 a regra sem aspas também reescreve `api_key = os.environ["API_KEY"]`. Escolha entre integridade da resposta e nenhum texto cru em disco; não mudei a gravação.
- D89-1 Média: explorar e reavaliar no motor de insights copiam o texto de lições `private_human` para insights `project_shared` que todo agente do projeto lê no incubador e ao retomar uma tarefa; a CLI `insight` usa papel humano por padrão (nove árvores; P-Y89: insight herda a visibilidade mais restrita, agente vê 0).
- D89-2 Média (lacuna do meu P-H59): no modo estrito, `insight --explore` pela CLI, sem concessão, lê a memória privada e a publica para os agentes; as funções do `Store` já recusavam (3 de 3 integradas; P-Y89: código 2 e nada vaza).
- D89-3 Baixa: `connect` por agente ou worker sem lista de projetos leva a lição do projeto A para agentes que só têm acesso a B (P-Y89: só lições globais).
- D89-4 Baixa (lacuna do meu P-U85): segredos ficam crus no texto dos insights (P-Y89: limpos).
- D90-1 Média: na reconstrução de rota com ponto de reconexão escolhido, os sucessores naturais do nó que falhou perdem a dependência e ficam prontos antes do trabalho anterior; o resumo automático não os cita e a prévia os chama de não afetados (nove árvores; P-Z90: nenhuma dependência perdida, resumo cita os religados).
- D90-2 Baixa: o nó novo pode chegar concluído ou pulado, arestas de substituição podem ligar nós antigos e quem propõe pela API troca o resumo automático pelo próprio, sem nada disso aparecer para quem aprova (P-Z90: recusados, e o resumo automático vai sempre junto).
- D90-3 Baixa: lista de arestas vazia e explícita (nós em paralelo) vira cadeia (P-Z90: respeitada).
- D90-4 Baixa (lacuna do meu P-U34): erros de plano (`DagError`) pela CLI saem com rastreamento do Python, 789 a 1.790 caracteres e código 1, em `route-reconstruct`, `dag-revision` e `dag-proposal` (P-Z90: JSON curto, código 2).
- D91-1 Média: o worker grava na memória coletiva, contra a decisão de que só o coordenador escreve; uma lição global sua fica em 1º para agentes de outros projetos e entra nos insights deles, e 3 lições tiram a legítima das 3 que o `explore` usa; no modo estrito do meu P-H59 a lição global não pedia concessão (nove árvores; P-E91: worker recusado, global pede concessão para todos os projetos no modo estrito).
- D91-2 Baixa: o worker grava com `project_id` de outro projeto, assina como `human` fora do modo estrito e não tem limite de volume (300 lições em ~30 ms) (P-E91: worker recusado).
- D91-3 Baixa: o texto da lição não passa pela limpeza de segredos; uma lição global com segredo chega crua aos agentes de todos os projetos, mesmo com P-U85 (P-E91: limpo onde há P-U85).
- D92-1 Média: um baseline adulterado, sem assinatura e com hashes recalculados, passa no comando de auditoria pública da documentação com código 0 e "SUCESSO", e o `--cross-check` concorda, com a chave oficial disponível (P-V92: `--require-signature` na documentação reprova).
- D92-2 Baixa: "Comprovada por Chave Pública Oficial" vale para qualquer chave: a da pasta atual com o verificador copiado sozinho, a de `--public-key` e até uma de expoente 1, sem chave privada (P-V92: chave oficial fixada pelo módulo, expoente 65537).
- D92-3 Baixa: a fingerprint do relatório nunca é comparada com a da chave, e a fingerprint oficial não sai do módulo por nenhuma forma comum (P-V92: compara e mostra o SHA-256 calculado do módulo).
- D93-1 Média: um manifesto de envio assinado e uma única aprovação humana viraram 21 orçamentos (63 envios em vez de 3) só com espaços no `authorization_id`, porque a assinatura e a aprovação ignoram espaços nas pontas e o anti-replay não (P-A93: identificador com espaço ou caractere invisível recusado).
- D93-2 Média: o piloto real aceita como "Manifesto formal comprovado" um JSON sem assinatura e, sem o arquivo do trust store, confia na chave do próprio manifesto (P-A93: sem autoconfiança; legado marcado "NÃO assinado"; `--require-signed-manifest`).
- D93-3 Baixa: o verificador público declara o nível humano verificado só com um booleano e aceita uma aprovação que não confere quando não tem autoridade (P-A93: aprovação sem autoridade recusada; `require_human_approval`, usado pelo `atomic_quota`).
- D93-4 Baixa: manifesto sem prazo máximo; um de 100 anos passa (P-A93: validade depois da emissão e até 30 dias).
- D94-1 Média: a defesa contra truncamento da trilha de auditoria dos workers não resiste a quem escreve no banco: o arquivo externo `auth/audit.anchor` usa a mesma assinatura da tabela de âncoras e é recriado a partir dela, e `reconcile_anchor()` sobrescreve a prova; 3 eventos apagados passam na verificação nas nove árvores (P-W94: assinatura externa em domínio próprio; a recuperação recusa regredir uma âncora autêntica e deixa evento assinado `anchor_reconciled`).
- D94-2 Média: a limpeza da trilha de auditoria não olha `reason`, `error`, textos nem argumentos e não conhece `senha`, `passwd` ou `cookie`; 9 de 10 segredos inventados ficaram gravados em claro numa tabela que proíbe apagar (P-W94: 0 de 10).
- D94-3 Baixa: a mesma limpeza apaga números com "token" no nome, então a trilha perde o limite `native_output_tokens` de cada spawn e as contagens de tokens (P-W94: números preservados).
- D94-4 Baixa: o `event_id` fica fora do hash e do HMAC da trilha (sem patch: mudaria o formato; recomendado para a próxima versão do formato).
- D95-1 Média: o worker isolado pelo Landlock manda sinais a qualquer processo da mesma conta (o processo de teste morreu) e conecta em sockets unix abstratos de fora, nas nove árvores, porque a regra não usa os escopos de IPC da ABI 6 (P-F95: escopos ligados com ABI 6 ou mais).
- D95-2 Média: o worker isolado conecta em qualquer socket unix com caminho que a conta abra (agente SSH, barramento da sessão, Docker); o Landlock deste kernel não cobre isso (sem patch: precisa de conta separada, filtro de `connect` ou namespace, decisão do Maxx).
- D95-3 Baixa: o worker isolado cria FIFOs e sockets em qualquer pasta gravável pela conta, inclusive a pasta privada do Coordinator, porque a regra não trata esses tipos de criação (P-F95: só dentro da pasta da execução).
- D96-1 Média: a cerca de orçamento compartilhado entre workers (`SharedFlightBudgetFence`, pública e documentada como contrato de produção) recusa registrar consumo que já aconteceu; o gasto acima do teto some da conta e a liberação devolve o orçamento: 2.500 tokens gastos e 1.000 registrados num teto de 1.000, nas nove árvores; dois testes da suíte exigem isso (P-B96: consumo sempre registrado e estouro sinalizado; muda os dois testes, aceite do Maxx).
- D96-2 Baixa: a mesma cerca soma custos em ponto flutuante e não aceita 10 reservas de US$ 0,001 num teto de US$ 0,010, o exemplo da documentação (P-B96: nanodólares inteiros).
- D96-3 Baixa: estimativas fracionárias de tokens são truncadas para baixo; 0,99 não reserva nada (P-B96: arredonda para cima).
- D97-1 Média: o avaliador de segurança do benchmark (`SecurityOracle`) grava "zero segredos vazados" no relatório assinado para 11 de 12 formatos comuns de credencial na saída do candidato, inclusive 5 que o próprio scrubber do projeto redige (9 de 9 árvores; P-S97: 12 de 12).
- D97-2 Média: a prova de imutabilidade do mesmo avaliador altera só `task_id`; um gatilho limitado a essa coluna é certificado imutável enquanto custo, tokens e resultado são reescritos no banco (9 de 9; P-S97 testa coluna por coluna).
- D97-3 Baixa: `model_name`, `worker_identity`, `run_id`, `error_category` e `provider` não passam pelo scrubber nem pelo avaliador; chave fica em claro no banco com veredito limpo (P-S97 sinaliza).
- D98-1 Média: as métricas de telemetria transformam custo ou duração `NaN`, `-inf` ou negativos em `0.0` com proveniência "medida"; o avaliador de eficiência do benchmark aprova o orçamento (9 de 9; P-M98 marca como desconhecido e o avaliador recusa).
- D98-2 Baixa: `total_tokens` declarado menor que entrada mais saída é aceito como está, e negativo vira 0; 1 milhão de tokens passa num teto de 2.500 (P-M98 usa no mínimo entrada mais saída).
- D98-3 Baixa: saída do candidato que não é JSON (`set`, `bytes`, objeto) derruba `run_task` e a linha equivalente do `baseline_runner.py`, e o relatório da tarefa se perde (P-M98 normaliza antes de contar).
- D99-1 Média: num plano de tarefa, um `node_id` repetido substitui o passo anterior sem aviso, em revisões e em propostas de rota; um pré-requisito pode sumir e o passo seguinte fica pronto (9 de 9; P-G99 recusa).
- D99-2 Baixa: chave do dicionário diferente do `node_id` grava uma revisão que o próprio validador recusa ao reler e que quebra `get_ready_nodes` com `KeyError` (P-G99 recusa).
- D99-3 Baixa: status fora da lista e título vazio são aceitos porque `PlanNode.validate()` nunca é chamado; o passo nunca fica pronto e o plano para sem erro (P-G99 chama a validação).
- D99-4 Baixa: ciclo de plano com mais de cerca de 1.000 passos dá `RecursionError` em vez de `CycleDetectedError`; a ordenação com `list.pop(0)` leva 3,5 s com 200 mil passos (P-G99 usa pilha e fila; 0,4 s).
- D100-1 Baixa: o contrato headless procura a flag proibida como trecho do comando inteiro; uma tarefa que só cita `--auto-approve` ou `--dangerously-skip-permissions` derruba toda tentativa com opencode, gasta a chamada e põe o modelo em espera por 60 s; "-y" na pasta do coordenador ou no nome do modelo recusa o codex sempre (9 de 9; P-C100 compara por argumento).
- D100-2 Baixa: o mesmo contrato aceita 8 de 8 flags com o efeito das proibidas vindas do launcher configurado (ignorar sandbox e aprovações no codex, `-c sandbox_mode`, `--permission-mode bypassPermissions`, `--allowedTools`, `--add-dir`, `--mcp-config` extra); o efeito nas CLIs reais não foi executado (P-C100 recusa).
- D101-1 Baixa: custo e tokens informados pelo worker não são conferidos; NaN, infinito, negativo e `True` entram no uso gravado com contabilidade "completa", e na avaliação de rotas um custo NaN ou negativo põe o candidato errado em primeiro (com NaN, até o mais caro; 9 de 9; P-U101 corrige).
- D101-2 Baixa: a saída `json` do worker aceita `NaN`, `Infinity` e chave repetida; a primeira chave some sem aviso e o texto devolvido não é JSON padrão (P-U101 recusa).
- D102-1 Baixa: a troca global para busca verificada (`knowledge_migration.switch_to_verified`) decide pelo que o supervisor que chama consegue ler; com um supervisor só do P1, a troca passa com 0% de perda vista e os agentes do P2 vão de 4 para 0 resultados; as privadas do humano também ficam fora da conta (3 de 3 árvores com o módulo; só API, sem comando; P-N102 corrige).
- D102-2 Baixa: o limite `max_vanish_ratio` não é validado; NaN desliga a conferência sem marcar a troca como forçada (P-N102 recusa).
- D103-1 Média: `export --task --to` (e `Coordinator.export_context`) segue link simbólico no destino e nas pastas do caminho; um worker confinado ao projeto que planta um link com o nome do pacote faz a exportação do usuário sobrescrever ou criar arquivo fora do projeto, e o texto do checkpoint, que vem em parte do worker, chega intacto: num arquivo lido pelo shell, `$(…)` vira comando executado (9 de 9 árvores). Precisa que o usuário exporte para dentro do projeto com um nome que o worker conheça (P-E103 corrige).
- D104-1 Média (achado de patch meu): a limpeza de segredos dos meus P-U85 e P-S37 leva tempo cúbico com um nome de chave encadeado sem segredo (`token-token-…=(`): 1.200 caracteres levam ~1 s e 4.800 passam de 10 s ao gravar o resultado, o checkpoint ou a captura de conhecimento de um agente (seis árvores com o patch; as bases não têm o problema). O texto pode vir do worker ou de um arquivo ou página que ele leu, e o coordenador fica preso sem limite de tempo (P-R104 corrige).
- D95-4 Baixa: com `agy` e `opencode` o prompt vai no argumento, e um prompt igual a um caminho libera a leitura da pasta desse arquivo para o worker (P-F95: o prompt nunca libera leitura).
- D70-4 observação: a verificação de pouso aceita evidência textual sem artefato nem execução.
- D71-1 Baixa: o worker que sai da área permitida desfaz o próprio bloqueio com um checkpoint comum (3 de 3 nas bases; 0 com P-D71 quando o papel é declarado).
- D72-1 Média: o worker retém um recurso incerto e a ativação passa sem o token que desliga a checagem de recursos limpos (3 de 3 bases; 0 com P-L72).
- D72-2 Baixa: recurso compensado volta a `retained`.
- D72-3 Baixa: a autorização da compensação irreversível é um sim/não do chamador; o worker apagou um arquivo protegido.
- D80-1 Baixa (lacuna do meu P-H59): no modo estrito, a compensação de recurso protegido não pedia concessão humana; sem papel declarado, o arquivo protegido era apagado (3 de 3 árvores integradas; 0 com P-G80).
- D73-1 Média: com P-L72, o worker ainda tira o recurso do estado incerto declarando o efeito aplicado sem o arquivo existir, e a ativação passa (3 de 3 bases e `mint_full72`; 0 com P-C73).
- D73-2 Baixa: recurso compensado ou retido volta a `applied`.
- D73-3 Baixa: o hash pós-aplicação informado pelo chamador é gravado sem conferir com o disco.
- D69-1 Alta (na tabela acima): o comando oficial `dag-revision --set` contorna todo o caminho proposta → aprovação → ativação, e com isso P-H59, P-H66 e P-I68.

## 5. Hipóteses descartadas

| Hipótese | Por que foi descartada | Missão |
|---|---|---|
| Processo morto no meio da transação trava ou corrompe o banco | 0 em 5 corridas com SIGKILL | DUET-035 |
| Worker consegue fazer o broker gravar fora da sandbox pela caixa de correio | gravação por descritor com `O_NOFOLLOW`/`O_EXCL` | DUET-043 |
| Mais respostas "desconhecido" em mi25 indicam regressão | a proporção depende do braço; nenhuma chave com fato verificado voltou desconhecida | DUET-031 |
| P-A18 mantém a espera da pesada limitada com processos reais, na mesma margem | não mantém; exigiu P-A18.1 | DUET-038 |
| "hol1000 basta" para o despachante | deixou 1 pesada sem começar em todas as sementes | DUET-038 |
| O ganho de tempo das correções soma | o ganho é quase todo de P-O51; as outras são neutras | DUET-053 |
| P-M39 resolve sozinha a janela da busca verificada | só muda qual lado perde; precisa de P-M45 | DUET-054 |
| A busca integrada muda resultados em relação à main | as diferenças vinham da janela de 1.000 da main (D39-1); contra a base correta, 0 diferenças | DUET-055 |
| O formato universal `request(op, args)` é melhor que a interface MCP tipada | perde validação de contrato e exige chamada extra | DUET-020 |
| O teto de 50 tarefas no bootstrap basta | acima de 58 a duplicação volta (31 de 180 com 70) | DUET-033 |
| Criar os subsistemas do `Store` só quando usados reduz o tempo por comando | os construtores somam menos de 0,1 ms; o custo restante está no import e em 22 classes `@dataclass` (11–14 ms) [D] | DUET-077 |
| Depois das correções de autoridade, ainda há método do `Store` sem guarda que muda um portão | varredura estática com leitura manual: nenhum; os que sobram são trabalho normal do worker ou não são lidos por portões [D] | DUET-073/074 |

## 6. Falhas críticas

**Nenhuma falha classificada como Crítica foi confirmada** nas bases como elas são executadas pelos launchers padrão. Um caso vira Crítico em uma configuração comum:

- **D16 com worker que tem shell com escrita na mesma conta do SO** (ou a própria sessão de IA coordenadora). O processo pode se declarar humano, aprovar trajetórias, ler a chave do supervisor e emitir tokens de capacidade. [F, com processos reais; nenhum agente real foi usado]
- **Mitigação que fecha:** rodar os agentes com outra conta do SO (13 de 13 ataques recusados com contas separadas mais o modo estrito, DUET-059).
- **Mitigação parcial na mesma conta:** P-H59 fecha os 8 ataques que passam pelas interfaces do produto. Não fecha 5: ler a chave (A2), emitir token com ela (A4), usar a concessão lida do disco (A7) e trocar a chave pública (A9a/b; A9 só é detectado com a chave fixada no ambiente).
- **Caminho paralelo que P-H59 não cobria (D69-1, DUET-069):** mesmo no modo estrito, o comando oficial `dag-revision --set` troca o plano ativo sem concessão. Com P-R69, o worker é recusado e o humano precisa de concessão `dag_approve`. [F, VI]

## 7. Correções propostas

Todas são desta auditoria, isoladas, com teste que falha sem a correção e passa com ela, e com mutações. **Nenhuma foi integrada ao Core local.** Os hashes de todos os arquivos estão em `data/SHA256SUMS_patches.txt`.

**Conjunto de 16 (main e alpha.2, DUET-053):**
- P-A1 + P-A1.1: estado terminal.
- P-C29 + P-C29.1: bootstrap.
- P-S37: limpeza de segredos.
- P-M37: erros MCP com motivo.
- P-M39 e P-M45: busca da memória.
- P-S42: abertura contida no broker.
- P-A46: aprovações do broker.
- P-E48: credenciais.
- P-T49 e P-T50: saída compacta.
- P-U34: erros da CLI.
- P-U47: checkpoint.
- P-D52: execuções de outro contêiner.
- P-T19: contabilidade de uso.
- P-O51: importação preguiçosa.

**Só na árvore do PROBATIO 002 (DUET-054):**
- P-M25: busca por chave de fato.
- P-D17: compensação externa.
- P-D41: arrendamento no Store.
- P-M39 e P-M45 rebaseadas.
- P-F54: janela da busca verificada.

**Adaptativo:** P-A18 + P-A18.1, que precisam do módulo adaptativo e não entram na main.

**Por cima das três integradas:**
- P-D57 e P-D57.1: banco danificado.
- P-K79 (opcional, decisão do Maxx): soma SHA-256 do objetivo e do snapshot de cada tarefa, conferida a cada leitura; letra trocada no arquivo passa de 60 de 60 silenciosas para 120 de 120 detectadas; +2 a +8 µs por leitura (DUET-079) [VI].
- P-E63: importações tardias.
- P-P81: caminhos relativos do plano de voo e dos passos valem a partir do projeto da tarefa, e a raiz cobre tudo (DUET-081, D81-1, D81-2, D70-3); 54 de 54 cenários certos nas seis árvores; versão só de `mission.py` para main, alpha.2 e PROBATIO puras [VI].
- P-B82: com plano de voo, o livro de recursos só aceita arquivo dentro dos caminhos permitidos, e a compensação de MODIFY confere a cópia com o `pre_hash` antes de escrever (DUET-082, D82-1, D82-2); 24 de 30 cenários certos (o que falta é o caso sem plano, mantido de propósito); aplica nas seis árvores [VI].
- P-L83: a compensação de arquivo confere se o caminho gravado ainda é o caminho real e, em POSIX, apaga e escreve sem seguir link em nenhuma pasta (DUET-083, D83-1); 48 de 48 cenários certos nas seis árvores [VI].
- P-S84: a cópia informada como texto vira arquivo 0600 numa pasta 0700, e a cópia do próprio livro é apagada depois da compensação (DUET-084, D84-1, D84-2) [VI].
- P-R84: a pasta do coordenador fica 0700 ao abrir, com `AI_COORDINATOR_SHARED_ROOT=1` para quem compartilha de propósito (DUET-084, D84-3); outra conta passa a receber `PermissionError` (6 de 6) [F].
- P-U85: uma lista única de formas de segredo usada pelas quatro limpezas e pela memória coletiva (DUET-085, D85-1, D85-2): 1.080 de 1.080 segredos removidos, nenhuma frase comum nova alterada, memória 0 de 36; custa +0,2 a +0,85 ms por snapshot de 10 KB [VI].
- P-X86: precedentes de experimentos buscados a partir das observações aceitas, rejeição humana retira o precedente, limpeza de segredos nas observações (DUET-086, D86-1, D86-2, D86-3): 72 de 72 buscas acham o precedente, 0 de 36 segredos; com 3.000 experimentos revisados a busca leva ~25 ms [VI].
- P-W88: log da saída dos workers por linha inteira com a lista única, chave privada segurada até fechar, resposta extraída da saída crua em memória (até 8 milhões de caracteres) e falha com aviso acima disso (DUET-088, D88-1, D88-2, D88-3): 30 de 30 segredos fora do log, 20 de 20 respostas iguais, 7 de 7 tarefas ponta a ponta concluídas; depende do P-U85 [VI].
- P-Y89: insights herdam a visibilidade mais restrita das lições usadas, `connect` por agente sem lista só usa lições globais, texto dos insights limpo de segredos e, nas integradas, a CLI `insight` com papel humano pede concessão no modo estrito (DUET-089, D89-1 a D89-4): o agente passa a ver 0 lição privada, no incubador e no `resume` [VI].
- P-Z90: reconstrução de rota mantém os sucessores naturais atrás da rota nova, recusa nó novo que não esteja pendente e aresta entre nós antigos, respeita lista vazia, sempre grava o resumo automático, mostra os nós religados na prévia e, onde há P-U34, trata erro de plano como JSON (DUET-090, D90-1 a D90-4): 0 dependências perdidas, 39 testes antigos de reconstrução iguais [VI].
- P-E91: o worker não grava na memória coletiva, o texto da lição é limpo de segredos e, onde há P-H59, lição global pede concessão para todos os projetos no modo estrito (DUET-091, D91-1 a D91-3): 0 de 300 lições do worker gravadas, a legítima volta a 1º [VI].
- P-V92: o verificador do baseline fixa a chave oficial pelo SHA-256 do módulo, não procura chave na pasta atual, recusa expoente diferente de 65537, compara a fingerprint e ganha `--require-signature`, que a documentação passa a usar (DUET-092, D92-1 a D92-3): o baseline adulterado sem assinatura reprova no comando da documentação; chave do atacante nunca mais sai como "Oficial" [VI].
- P-A93: identificadores do manifesto sem espaço nem caractere invisível, aprovação humana conferida ou recusada no verificador (modo `require_human_approval`, usado pelo `atomic_quota`), validade de no máximo 30 dias, e o piloto sem autoconfiança na chave do manifesto e com `--require-signed-manifest` (DUET-093, D93-1 a D93-4): 0 de 20 variantes viram orçamento; aprovação falsa recusada [VI].
- P-W94: âncora externa da trilha de auditoria assinada em domínio próprio, recuperação que não regride âncora autêntica e deixa evento assinado, limpeza de segredos em `reason`, `error`, textos e argumentos, números de tokens preservados.
- P-F95: isolamento do worker no Linux que trata a criação de sockets, FIFOs e dispositivos, liga os escopos de sinal e de socket abstrato com ABI 6 ou mais, e não deixa o texto do prompt liberar leitura.
- P-B96: cerca de orçamento compartilhado que sempre registra o consumo real, sinaliza o estouro, soma custos em nanodólares inteiros e arredonda tokens para cima.
- P-S97: avaliador de segurança do benchmark com pelo menos os padrões do scrubber do projeto mais PEM, JWT e chaves comuns, verificação dos campos de texto e da linha gravada, e prova de imutabilidade coluna por coluna (DUET-097, D97-1 a D97-3): 12 de 12 formatos pegos, gatilho parcial reprovado, nenhum teste existente muda [VI].
- P-M98: métricas de telemetria inválidas viram desconhecidas em vez de zero medido, total de tokens nunca abaixo das partes e saída que não é JSON não derruba a execução (DUET-098, D98-1 a D98-3): 0 de 11 casos inválidos aprovados, controles intactos, nenhum teste existente muda [VI].
- P-G99: planos com `node_id` repetido, chave diferente do id, status inventado ou título vazio são recusados, e ciclo longo dá o erro de ciclo (DUET-099, D99-1 a D99-4): 0 de 7 planos inválidos gravados, controles iguais; 17/17 testes nas seis árvores `_99`, 8/8 mutações; suítes iguais às bases.
- P-C100: o contrato headless dos workers compara flags por argumento e recusa as de mesmo efeito (DUET-100, D100-1 e D100-2): 5 de 5 comandos legítimos aceitos, 8 de 8 combinações perigosas recusadas, tarefa que cita a flag termina `complete`; 12/12 testes nas seis árvores `_100`, 13/13 mutações; suítes iguais às bases.
- P-U101: uso informado pelo worker e avaliação de rotas aceitam só números finitos e não negativos (DUET-101, D101-1 e D101-2): valor inválido sai do uso e a contabilidade vira "partial"; o honesto ou o mais barato fica em primeiro em 7 de 7 rankings; JSON com `NaN`, `Infinity` ou chave repetida é recusado; 12/12 testes nas seis árvores `_101`, 12/12 mutações; suítes iguais às bases.
- P-N102: a troca para busca verificada conta todas as entradas ativas, sem mostrar ao supervisor o que ele não lê, e o limite só aceita número de 0 a 1 (DUET-102, D102-1 e D102-2): troca recusada quando outro projeto perderia 4 de 5; NaN, `True`, texto e fora da faixa recusados; 11/11 testes nas duas árvores `_102`, 9/9 mutações (mais 1 equivalente); suítes iguais às bases.
- P-E103: o export recusa caminho que passe por link simbólico dentro do projeto, antes e depois de criar as pastas, e grava num arquivo novo trocado pelo destino com `os.replace`, então um link no destino é substituído e o alvo não muda; `characters` passa a contar o texto gravado (DUET-103, D103-1): 0 de 4 escritas fora nas seis árvores, 11 testes.
- P-R104: no máximo 8 partes antes e 8 depois da palavra-chave no padrão de nome de chave de `secret_scrub` e, nas integradas, no de P-S37 (DUET-104, D104-1): 18 de 18 medidas com 4.800 caracteres hostis em até 0,07 s, 12 testes; os formatos de segredo de antes continuam limpos.
- P-V87: código HTTP só com contexto, linha livre do worker bloqueia no máximo 5 min mantendo o escopo, chave inválida reconhecida, Retry-After até 1 h (DUET-087, D87-1, D87-2, D87-3): 5 de 8 falhas comuns passam a tirar só o modelo e as outras 3 ficam 5 min; 7 de 7 mensagens reais certas; testes antigos de classificação iguais [VI].
- P-G80: no modo estrito, compensar recurso protegido ou irreversível exige concessão assinada `resource_compensate` para o projeto (DUET-080, D80-1); 21 de 21 cenários certos; variante `_probatio` para a família PROBATIO [VI].
- P-L75: telemetria cognitiva carregada sob demanda em `storage.py` (DUET-075); −8 a −20 ms por comando em pares intercalados, duas rodadas [F].
- P-T78: só testes; torna portáteis para o 3.11 e o 3.12 os testes de P-E63, P-H60 e P-H65 (DUET-078, D78-1) [VI].

**Autoridade humana, opcionais, ligadas por uma chave pública em `auth/` (material privado):**
- P-H59: concessão humana assinada.
- P-H60 e P-H60.1: portão MCP.
- P-H65: devolve o uso quando nenhum worker foi chamado.
- P-H66: ativar uma proposta pede concessão.

**Invariantes (DUET-068, material privado):** P-I68: worker não define invariante; enfraquecer ou trocar de tarefa pede o token administrativo.

**Plano ativo (DUET-069, material privado):** P-R69: worker não cria revisão de plano; trocar o plano ativo pede concessão humana `dag_approve` no modo estrito e, se a tarefa tem invariante obrigatório, o token administrativo (o caminho normal passa a ser proposta e ativação).

**Plano de voo (DUET-070, material privado):** P-F70: worker não define o plano de voo, não aprova verificação de pouso e não conclui a tarefa; enfraquecer um plano existente pede o token administrativo. P-D71: o checkpoint do worker não limpa o bloqueio por acesso fora da área; o do coordenador continua limpando. P-L72: worker não retém recurso nem declara autorização de compensação; compensado não volta a retido. P-C73: confirmar efeito aplicado só a partir de intenção (ou reconfirmar); sair do estado incerto é do coordenador; arquivo precisa existir e o hash precisa conferir.

**Substituída:** P-E22, por P-O51.

**Decisões que ficam com o Maxx:**
- teto do P-C29;
- valores do P-A46;
- mudança de formato de P-T49 e P-T50;
- saída 0 depois de um pedido de cancelamento virar `cancelled` ou não;
- custo às leves no despachante (+26% a +150% no p95);
- adotar ou não o modo estrito e as contas separadas.
- exigir artefato ou execução como evidência de pouso (D70-4);
- criar uma operação explícita, com token, para liberar um desvio de rota (P-D71 mantém a liberação pelo checkpoint do coordenador);
- trocar a chave da tabela `invariants` para `(task_id, id)`, com migração (D68-2).
- qual camada fecha a conexão do worker a sockets unix com caminho fora da pasta: conta separada, filtro de `connect` ou namespace (D95-2);
- aceitar que a cerca de orçamento registre o estouro em vez de escondê-lo, mudando `test_11` e `test_12` (P-B96).
- adotar ou não a soma de conferência das tarefas (P-K79);
- quando apagar as cópias de recursos confirmados ou retidos (P-S84, P-R84);
- se o `result.md` continua passando pela limpeza de segredos, que altera respostas com código (D88-4);
- reclassificar os insights gravados antes de P-Y89 e limpar as lições gravadas antes de P-E91;
- tornar `--require-signature` o padrão do verificador do baseline (P-V92);
- tornar padrão a aprovação humana conferida e o manifesto assinado, e confirmar o limite de 30 dias (P-A93);
- criar um registro da trilha de auditoria fora da máquina, o único jeito de distinguir apagamento de queda real (D94-1);
- pôr o `event_id` no hash da trilha na próxima versão do formato (D94-4);
- trocar a lista de flags proibidas por uma lista de permitidas por cliente no contrato headless (recomendação de P-C100);
- se a migração para busca verificada ganha comando na CLI e se `force=True` deve exigir concessão humana (P-N102).

## 8. Comparações com agentes nativos

**Com o fluxo nativo** (script mínimo com SQLite fazendo criar → checkpoint → retomar; 3 sementes × 30 fluxos; ordem embaralhada) [F]:

| Árvore | p50 por fluxo | vezes o nativo | memória máx. |
|---|---|---|---|
| nativo | 83–89 ms | 1,0× | 14 MB |
| main | 532–556 ms | 6,4–6,7× | 36–39 MB |
| main integrada | 422–437 ms | 5,0–5,2× | 27–28 MB |
| alpha.2 integrada | 439–455 ms | 5,1–5,2× | 28 MB |

Depois de P-E63, um comando cai mais 10% a 21% (`context`: 136 → 115 ms na main integrada). Cerca de 100 ms por comando continuam sendo importação dos módulos do próprio pacote (DUET-063). Desses, o teto do que carregar subsistemas sob demanda pode tirar é ~53 ms; P-L75 tira a telemetria (−8 a −20 ms por comando, DUET-075) e o resto pede criar missão, livro de recursos e experiência sob demanda no `Store`.

**Com agentes nativos reais** (Claude Code, Codex, OpenCode usados sozinhos): **não foi feita.** Isso exige cota de agentes reais e chamadas a modelos, que não foram autorizadas. A comparação de tokens também ficou só na infraestrutura: bytes medidos e estimativa rotulada, sem tokens reais.

## 9. Métricas

- **Missões:** 90 (DUET-014 a DUET-104, sem DUET-024).
- **Checkpoints:** 42 (CP-001 a CP-042).
- **Achados:** 85 (11 Altas, 34 Médias, 37 Baixas, 3 observações). Oito são de patches meus, já corrigidos.
- **Patches:** 133 arquivos (correções, variantes, combinados e testes). **Testes:** 68 arquivos. **Scripts:** 225. **Dados brutos:** 40 MB.
- **Suítes completas, mesma lista de falhas da base em todas as rodadas:**

| Árvore | Falhas | Testes |
|---|---|---|
| main integrada com tudo (`mint_full75`, com P-T78) | 8 | 1.351 aprovados |
| alpha.2 integrada com tudo (`a2int53_full75`, com P-T78) | 8 | 1.398 aprovados |
| PROBATIO integrada com tudo (`miintf54_full75`, com P-T78) | 2 | 1.382 aprovados |
| as mesmas três mais P-K79 (`*_full79`) | 8 / 8 / 2 | 1.359 / 1.406 / 1.390 aprovados |
| as mesmas três mais P-G80 (`*_full80`) | 8 / 8 / 2 | 1.369 / 1.416 / 1.400 aprovados |
| as mesmas três mais P-P81 (`*_full81`) | 8 / 8 / 2 | 1.377 / 1.424 / 1.408 aprovados |
| main, alpha.2 e PROBATIO puras só com P-P81 (`*_p81`) | 8 / 8 / 2 | 1.230 / 1.277 / 1.261 aprovados (bases: 1.223 / 1.270 / 1.254) |
| as integradas mais P-B82 (`*_full82`) | 8 / 8 / 2 | 1.386 / 1.433 / 1.417 aprovados |
| as puras com P-P81 e P-B82 (`*_p82`) | 8 / 8 / 2 | 1.239 / 1.286 / 1.270 aprovados |
| as integradas mais P-L83 (`*_full83`) | 8 / 8 / 2 | 1.395 / 1.442 / 1.426 aprovados |
| as puras com P-P81, P-B82 e P-L83 (`*_p83`) | 8 / 8 / 2 | 1.248 / 1.295 / 1.279 aprovados |
| as integradas mais P-S84 e P-R84 (`*_full84`) | 8 / 8 / 2 | 1.404 / 1.451 / 1.435 aprovados |
| as puras com P-P81 a P-R84 (`*_p84`) | 8 / 8 / 2 | 1.257 / 1.304 / 1.288 aprovados |
| as integradas mais P-U85 (`*_full85`) | 8 / 8 / 2 | 1.414 / 1.461 / 1.445 aprovados |
| as puras com P-P81 a P-U85 (`*_p85`) | 8 / 8 / 2 | 1.267 / 1.314 / 1.298 aprovados |
| as integradas mais P-X86 (`*_full86`) | 8 / 8 / 2 | 1.424 / 1.471 / 1.455 aprovados |
| as puras com P-P81 a P-X86 (`*_p86`) | 8 / 8 / 2 | 1.277 / 1.324 / 1.308 aprovados |
| as integradas mais P-V87 (`*_full87`) | 8 / 8 / 2 | 1.434 / 1.481 / 1.465 aprovados |
| as puras com P-P81 a P-V87 (`*_p87`) | 8 / 8 / 2 | 1.287 / 1.334 / 1.318 aprovados |
| as integradas mais P-W88 (`*_full88`) | 8 / 8 / 2 | 1.446 / 1.493 / 1.477 aprovados |
| as puras com P-P81 a P-W88 (`*_p88`) | 8 / 8 / 2 | 1.299 / 1.346 / 1.330 aprovados |
| as integradas mais P-Y89 (`*_full89`) | 8 / 8 / 2 | 1.457 / 1.504 / 1.488 aprovados |
| as puras com P-P81 a P-Y89 (`*_p89`) | 8 / 8 / 2 | 1.309 / 1.356 / 1.340 aprovados |
| as integradas mais P-Z90 (`*_full90`) | 8 / 8 / 2 | 1.468 / 1.515 / 1.499 aprovados |
| as puras com P-P81 a P-Z90 (`*_p90`) | 8 / 8 / 2 | 1.319 / 1.366 / 1.350 aprovados |
| as integradas mais P-E91 (`*_full91`) | 8 / 8 / 2 | 1.478 / 1.525 / 1.509 aprovados |
| as puras com P-P81 a P-E91 (`*_p91`) | 8 / 8 / 2 | 1.327 / 1.374 / 1.358 aprovados |
| as integradas mais P-V92 (`*_full92`) | 8 / 8 / 2 | 1.487 / 1.534 / 1.518 aprovados |
| as puras com P-P81 a P-V92 (`*_p92`) | 8 / 8 / 2 | 1.336 / 1.383 / 1.367 aprovados |
| as integradas mais P-A93 (`*_full93`) | 8 / 8 / 2 | 1.509 / 1.556 / 1.540 aprovados |
| as puras com P-P81 a P-A93 (`*_p93`) | 8 / 8 / 2 | 1.358 / 1.405 / 1.389 aprovados |
| as integradas mais P-W94 (`*_full94`) | 8 / 8 / 2 | 1.523 / 1.570 / 1.554 aprovados |
| as puras com P-P81 a P-W94 (`*_p94`) | 8 / 8 / 2 | 1.372 / 1.419 / 1.403 aprovados |
| as integradas mais P-F95 (`*_full95`) | 8 / 8 / 2 | 1.534 / 1.581 / 1.565 aprovados |
| as puras com P-P81 a P-F95 (`*_p95`) | 8 / 8 / 2 | 1.383 / 1.430 / 1.414 aprovados |
| as integradas mais P-B96 (`*_full96`) | 8 / 8 / 2 | 1.546 / 1.593 / 1.577 aprovados |
| as puras com P-P81 a P-B96 (`*_p96`) | 8 / 8 / 2 | 1.395 / 1.442 / 1.426 aprovados |
| as integradas mais P-S97 (`*_full97`) | 8 / 8 / 2 | 1.560 / 1.607 / 1.591 aprovados |
| as puras com P-P81 a P-S97 (`*_p97`) | 8 / 8 / 2 | 1.409 / 1.456 / 1.440 aprovados |
| as integradas mais P-M98 (`*_full98`) | 8 / 8 / 2 | 1.581 / 1.628 / 1.612 aprovados |
| as puras com P-P81 a P-M98 (`*_p98`) | 8 / 8 / 2 | 1.430 / 1.477 / 1.461 aprovados |
| as integradas mais P-G99 (`*_full99`) | 8 / 8 / 2 | 1.598 / 1.645 / 1.629 aprovados |
| as puras com P-P81 a P-G99 (`*_p99`) | 8 / 8 / 2 | 1.447 / 1.494 / 1.478 aprovados |
| as integradas mais P-C100 (`*_full100`) | 8 / 8 / 2 | 1.610 / 1.657 / 1.641 aprovados |
| as puras com P-P81 a P-C100 (`*_p100`) | 8 / 8 / 2 | 1.459 / 1.506 / 1.490 aprovados |
| as integradas mais P-U101 (`*_full101`) | 8 / 8 / 2 | 1.622 / 1.669 / 1.653 aprovados |
| as puras com P-P81 a P-U101 (`*_p101`) | 8 / 8 / 2 | 1.471 / 1.518 / 1.502 aprovados |
| PROBATIO 002 mais P-N102 (`miintf54_full102`, `mi_p102`) | 2 / 2 | 1.664 / 1.513 aprovados |
| integradas mais P-E103 (`*_full103`) | 8 / 8 / 2 | 1.633 / 1.680 / 1.675 aprovados |
| puras mais P-E103 (`m_p103`, `a2_p103`, `mi_p103`) | 8 / 8 / 2 | 1.482 / 1.529 / 1.524 aprovados |
| integradas mais P-R104 (`*_full104`) | 8 / 8 / 2 | 1.645 / 1.692 / 1.687 aprovados |
| puras mais P-R104 (`m_p104`, `a2_p104`, `mi_p104`) | 8 / 8 / 2 | 1.494 / 1.541 / 1.536 aprovados |

  As 8 falhas são de ambiente: a árvore não é repositório git.
- **Mutações:** cada correção tem seu script `scripts/m*_mutations.py` ou `mutate_*.py`. Nas últimas missões: P-D57.1 9/9, P-E63 4/4, P-H59 11/11, P-H60 6/6, P-H65 7/7, P-H66 3/3 (mais 1 equivalente), P-I68 7/7, P-R69 6/6 (mais 1 equivalente), P-F70 8/8, P-D71 5/5, P-L72 5/5, P-C73 7/7, P-L75 6/6, P-T78 10/10, P-K79 8/8, P-G80 10/10, P-P81 9/9, P-B82 9/9, P-L83 8/8 (mais 1 equivalente), P-S84 e P-R84 8/8, P-U85 10/10, P-X86 8/8, P-V87 8/8, P-W88 8/8, P-Y89 8/8, P-Z90 10/10, P-E91 7/7, P-V92 10/10, P-A93 12/12, P-W94 12/12, P-F95 10/10, P-B96 6/6 (mais 1 equivalente), P-S97 11/11 (mais 1 equivalente), P-M98 11/11, P-G99 8/8, P-C100 13/13, P-U101 12/12, P-N102 9/9 (mais 1 equivalente), P-E103 5/5 (mais 2 explicadas), P-R104 7/7.
- **Ordem de aplicação:** 21 de 21 ordens dão árvore idêntica na árvore do PROBATIO com 3 restrições de texto; em main e alpha.2, com 2 (DUET-062/067).
- **Custos medidos das correções:**
  - P-D57.1: microssegundos por chamada (+1,2 a +3,6 µs).
  - P-H59: 0,26 ms para resolver com chave e concessão.
  - Gateway de memória: −27% de propostas honestas e escrita p50 de 26,9 para 35,9 ms.
  - Índice de busca: +60% na gravação de memória e +24,6 KB fixos por instalação.

## 10. Recomendações de implementação local

Em ordem de prioridade. Nada disso deve ser feito sem revisão independente dos patches.

1. **Separar a conta do SO dos agentes da conta do humano e do coordenador.** É a única medida que fecha D16 e D42 por completo [F]. Sem ela, nenhum patch fecha a leitura da chave na mesma conta.
2. **Integrar primeiro as correções de integridade e segurança sem decisão pendente:** P-A1 + P-A1.1, P-S42, P-S37, P-E48, P-D57 + P-D57.1, P-D52, P-I68, P-R69, P-F70, P-D71, P-L72, P-C73, P-P81, P-B82, P-L83, P-S84, P-R84, P-U85, P-X86, P-V87, P-W88, P-Y89, P-Z90, P-E91, P-V92, P-A93, P-W94, P-F95, P-S97, P-M98, P-G99, P-C100, P-U101, P-N102, P-E103, P-R104 e, se o modo estrito for adotado, P-G80. Depois, trocar a chave da tabela `invariants` para `(task_id, id)` com migração. São pequenas, com testes e sem mudança de formato.
3. **Na árvore que tiver as compensações externas,** integrar P-D17 + P-D41 juntas (D41 fecha a janela que D17 sozinha deixa).
4. **Memória:** levar o gateway de único escritor (decisão do Maxx) do protótipo para o Core, com o Invariant Oracle e quórum 2 para fatos atestados. Até lá, P-M25 + P-M39 + P-M45 + P-F54 reduzem os ataques de volume e janela.
5. **Autoridade humana no modo ausente:** adotar P-H59 + P-H60 + P-H60.1 + P-H65 + P-H66 como modo estrito opcional. O próximo passo recomendado é ligar a concessão a uma chave efêmera do processo coordenador (fecha A7) e criar o fluxo de assinatura no app do Duet.
6. **Tokens:** P-T19 para contar o que já chega; depois medir tokens reais com autorização e orçamento específicos.
7. **Desempenho:** P-O51 + P-E63 + P-L75; para fluxos frequentes, usar o MCP de processo vivo. Criar os subsistemas do `Store` sob demanda não vale a pena (menos de 0,1 ms, DUET-077); o que sobra de D32-1 é importar mission, dag, invariants e resource_ledger e gerar 22 classes `@dataclass` (11–14 ms).
8. **Aplicar em ordem** conforme `scripts/s62_orders.py` e `scripts/s67_orders_probatio.py`: P-M37 antes de P-T50 e P-D17 antes de P-D41.

## 11. Patches e testes

- Patches: `patches/` (133 arquivos). Hashes: `data/SHA256SUMS_patches.txt`.
- Testes: `tests/` (60 arquivos). Hashes: `data/SHA256SUMS_tests.txt`.
- Cada missão em `RELATORIO_MISSOES.md` traz o sha256 abreviado do patch, o arquivo de teste, o controle negativo (quantos testes falham sem a correção) e o resultado das mutações.
- Montagem das árvores integradas: `scripts/d53_stack.sh` (main e alpha.2), `scripts/s62_orders.py` e `scripts/s67_orders_probatio.py` (ordens).
- **Material privado (não publicar enquanto o repositório estiver público):** P-S42, P-A46, P-E48, P-H59, P-H60, P-H60.1, P-H65, P-H66, P-I68, P-R69, P-F70, P-D71, P-L72, P-C73, P-T78, P-K79, P-G80, P-P81, P-B82, P-L83, P-S84, P-R84, P-U85, P-X86, P-V87, P-W88, P-Y89, P-Z90, P-E91, P-V92, P-A93, P-W94, P-F95, P-B96, P-S97, P-M98, P-G99, P-C100, P-U101, P-N102, P-E103, P-R104 e seus testes, e as missões DUET-042, 046, 048 (parte 3), 057, 058, 059, 060, 061, 065, 066, 068, 069, 070, 071, 072, 073, 074, 076, 078, 079, 080, 081, 082, 083, 084, 085, 086, 087, 088, 089, 090, 091, 092, 093, 094, 095, 096, 097, 098, 099, 100, 101, 102, 103, 104.

## 12. Limitações e pendências

**Do ambiente e do método:**
- Um host Linux na nuvem, como root, com 4 CPUs compartilhadas e Python 3.13.18. Windows e macOS não foram testados.
- Python 3.11 com `cryptography` não foi verificado, porque pediria instalar pacote.
- O pacote `mcp` só existe para o 3.13 neste host; as ferramentas MCP e os testes de P-H60 e P-H65 só rodaram no 3.13 (no 3.11 e 3.12 eles são pulados, DUET-078).
- Nenhum agente real e nenhuma chamada a modelo. Tokens só por bytes e estimativa rotulada.
- A candidata consolidada (2e02837 / c98eb4e) e a alpha.3 estavam ausentes. Não declaro compatibilidade com elas.
- O MCP RC4 do PC e o túnel não foram tocados nem testados, por regra.
- Todos os patches são meus. Os ataques a eles são revisão da própria autoria, não auditoria independente.
- A ordem de aplicação foi amostrada, não exaustiva, e a pilha posterior (D57 a H66) não foi testada em outras ordens.

**Por correção:**
- **P-C29:** acima de 58 tarefas ativas a duplicação volta; o teto é decisão do Maxx.
- **P-M45:** exige SQLite ≥ 3.43.
- **P-D41:** fica uma janela de queda entre a gravação e o arrendamento.
- **D40-2** e **D49-2:** sem correção.
- **P-E48:** não migra segredos que já estão gravados; também fica uma janela durante a criação.
- **P-T49 e P-T50:** mudam o formato da saída (decisão do Maxx).
- **P-D52:** tem limites de detecção.
- **D53-1:** custo fixo de +24,6 KB por instalação.
- **P-F54:** com mais de 100 notas iguais, a busca volta a ser inundada.
- **S1b e S5 das compensações:** dependem de recibo e lápide no destino. A autorização de compensação continua um booleano, e o destino real não foi testado.
- **P-K79:** não é assinatura (quem escreve no banco recalcula a soma); status, contadores e plano de voo ficam fora da soma; a listagem do `bootstrap` não confere; tarefas antigas só ganham soma no próximo checkpoint; depende de P-D57.
- **P-D57 e P-D57.1:** sem checksum por página; custo da verificação ao abrir; os outros bancos (cota e resiliência do openrouter, memória do adaptador) seguem sem proteção.
- **P-H59:**
  - A concessão é credencial ao portador (A7).
  - A2 e A4 dependem da chave do supervisor.
  - A9 só é detectado, não impedido.
  - Edição direta do banco na mesma conta continua possível.
  - Leituras sem projeto exigem concessão com `*`.
  - Não há fluxo no app do Duet.
- **P-H60:** a mesma conta pode editar o contador. Não foi testado com o MCP RC4, com o túnel nem com a candidata.
- **P-H65:** nenhum worker real foi lançado nos testes. Se houver transação aberta no momento da falha, o uso continua gasto.
- **P-H66:** a concessão também é ao portador; o papel do processo é declarado por ele mesmo; não há ferramenta MCP de ativação.
- **P-I68:** reaproveitar o mesmo nome de invariante noutra tarefa passa a ser recusado; a correção completa (chave `(task_id, id)`) pede migração e não foi feita; D68-3 não mudou.
- **P-R69:** `_create_plan_revision` continua acessível pela API Python na mesma conta do SO; sem modo estrito, quem omite o papel worker ainda troca o plano de tarefa sem invariante; o humano precisa de proposta e ativação para tarefa com invariante obrigatório, porque o CLI não recebe token administrativo.
- **P-F70:** com o papel omitido, o worker ainda aprova a verificação de pouso com texto livre; a defesa completa é a conta separada ou exigir artefato ou execução como evidência (D70-4, não mudado); D70-3 é corrigido por P-P81 (DUET-081).
- **P-B82:** sem plano de voo o livro de recursos continua aceitando qualquer caminho (oito testes do projeto dependem disso); quem chama a API ainda informa a cópia, agora conferida com o hash.
- **P-L83:** no Windows fica só a conferência do caminho real (sem abrir pasta por descritor), com uma janela curta entre conferir e agir.
- **P-S84 e P-R84:** cópias de recursos confirmados ou retidos continuam guardadas até alguém decidir quando a tarefa termina (decisão do Maxx); a limpeza de segredos não reconhecia senha em JSON (P-U85 resolve); permissões no Windows não medidas.
- **P-U85:** segredo dentro de JSON serializado duas vezes continua escapando; as trocas antigas de frases comuns ("token = self.auth.verify(...)") ficaram como estavam; senha solta numa frase, sem chave nem prefixo, não é reconhecível; custo +0,2 a +0,85 ms por snapshot de 10 KB.
- **P-X86:** retirar uma única observação aceita, sem rejeitar o experimento inteiro, pede um tipo novo de evento e migração da tabela; arquivar não retira (o agente também arquiva); a revisão humana vale tanto quanto a identidade declarada (D16); com milhares de experimentos revisados o custo cresce em linha (3.000 revisados: ~25 ms).
- **P-W88:** a gravação do `result.md` continua passando pela limpeza de segredos e altera respostas com código (D88-4, decisão do Maxx); a saída crua fica em memória até 8 milhões de caracteres por stream; o `codex` lê a resposta de arquivo e não passa por esse caminho; não medi com os CLIs reais.
- **P-Y89:** insights gravados antes do patch continuam como estão (reclassificar seria decisão do Maxx); o `connect` feito pelo humano com lição compartilhada ainda cruza projetos, por escolha dele e sem aviso; não medi com agentes reais.
- **P-Z90:** quem quiser pular um passo de propósito precisa de uma revisão do plano com o passo marcado como pulado; `unaffected_node_ids` da prévia ficou como estava (um teste antigo depende dele) e os religados vêm em `rewired_node_ids`; propostas gravadas antes do patch continuam como estão; nas árvores sem P-U34 o erro de plano continua saindo como rastreamento (é o D34-1).
- **P-E91:** o coordenador continua podendo gravar lição global fora do modo estrito (sem chave do humano não há como pedir concessão); a busca ainda dá peso ao que quem grava declara (tags, confiança, sucesso); nas árvores sem P-U85 o segredo continua cru; lições gravadas antes do patch continuam como estão (limpá-las é decisão do Maxx).
- **P-V92:** sem `--require-signature`, um relatório sem assinatura continua saindo com código 0 (agora com alerta), porque um teste existente define esse modo; trocar o padrão é decisão do Maxx. Não descobri como a fingerprint oficial publicada foi calculada, então o patch fixa o SHA-256 do módulo em vez dela.
- **P-A93:** sem `require_human_approval`, o verificador público ainda aceita o consentimento só booleano (agora com aviso no motivo), e sem `--require-signed-manifest` o piloto ainda aceita o manifesto legado (marcado "NÃO assinado"), porque testes existentes definem esses modos; trocar os padrões e o limite de 30 dias é decisão do Maxx. O envio real ao OpenRouter não foi executado.
- **P-C100:** um launcher configurado com flags que liberam ferramentas, pastas, sandbox ou aprovações passa a ser recusado; quem usa essas flags de propósito precisa tirar do launcher. A lista de proibidas continua sendo lista de proibidas: uma lista de permitidas por cliente seria mais forte e fica como recomendação. O efeito real das flags nas CLIs não foi executado aqui.
- **P-N102:** o supervisor ainda pode forçar a troca (`force=True`), agora com a conta global registrada; a migração não tem comando na CLI, então nenhum usuário real a executa hoje; só as três árvores do PROBATIO 002 têm o módulo.
- **P-E103:** fica uma janela curta entre a segunda conferência e a gravação em que uma pasta trocada por link ainda poderia desviar o arquivo; exportar para fora do projeto continua seguindo links, por escolha (é área do usuário); a escrita do worker pelo Landlock real não foi repetida nesta missão.
- **P-R104:** um nome com mais de 8 partes ligadas só por sublinhado antes ou depois da palavra-chave (`a_b_c_d_e_f_g_h_i_token=…`) deixa de ser limpo; com hífen antes da palavra-chave continua. A limpeza continua sendo por expressão regular sem limite de tempo; só os padrões de nome de chave foram medidos com texto hostil e as outras formas da lista ficaram lineares nas medidas.
- **P-U101:** um custo negativo legítimo (crédito ou estorno do provedor) passa a aparecer como desconhecido, como em P-M98; a validação continua em dois lugares (uso do worker e benchmark) em vez de uma função única.
- **P-G99:** um plano que hoje é gravado com passo repetido, chave trocada ou status fora da lista passa a ser recusado com `DagValidationError`; quem gera planos assim (agente ou humano) vê o erro em vez de um plano diferente do enviado. Não mexe em planos já gravados.
- **P-M98:** um custo ou duração inválidos agora reprovam a tarefa em vez de aprová-la; se algum provedor real devolver custo negativo por crédito ou estorno, ele passa a aparecer como desconhecido e precisa de tratamento próprio. A soma mínima de tokens ignora as partes de cache, porque em alguns provedores elas já estão dentro da entrada.
- **P-S97:** padrões de texto podem dar falso positivo em frases como "Bearer authentication" (o scrubber do projeto também as redige); formatos fora da lista, segredos codificados em base64 ou partidos em pedaços continuam passando. A prova por coluna supõe que a linha de prova representa as linhas reais; um gatilho com condição sobre outros valores pode escapar.
- **P-B96:** muda o contrato documentado da cerca (`test_11` e `test_12` passam a exigir o registro do estouro), por isso a integração depende do aceite do Maxx. A classe não é usada pelo runtime operacional hoje, só pelo benchmark.
- **P-F95:** o worker isolado ainda conecta em sockets unix com caminho fora da pasta (D95-2); o Landlock deste kernel não cobre isso. Em kernels sem ABI 6 os sinais e os sockets abstratos continuam livres (os testes que dependem disso são pulados lá). Testado só num kernel com ABI 7, sem worker real.
- **P-W94:** quem apaga o arquivo externo e chama `reconcile_anchor()` ainda esconde os eventos apagados; agora fica um evento assinado `anchor_reconciled`, mas distinguir isso de uma queda real exige um registro fora da máquina, que é decisão do Maxx. O `event_id` continua fora do hash (D94-4). Na primeira verificação depois do patch, o arquivo antigo aparece como "formato legado" até um `reconcile_anchor()` com o log conferido.
- **P-V87:** texto livre com palavra de conta ("AuthenticationError", "unauthorized") ainda tira o provedor por 5 min; a linha forjada ainda tira o cliente por 1 h (fechar pede contas do SO separadas, família D16); não medi o que cada CLI real (`codex`, `agy`) põe na primeira linha nem com o sandbox Landlock ligado.
- **P-D71:** com o papel omitido o worker ainda limpa o bloqueio; não há operação explícita de liberar desvio com token (decisão do Maxx).
- **P-L72:** só a API Python tinha essas operações; a autorização da compensação continua um sim/não para o coordenador fora do modo estrito; no modo estrito, P-G80 exige concessão assinada (DUET-080). Na família PROBATIO, que já tem P-D41, usar a variante `P-L72_resource_ledger_guard_probatio.patch`.
- **P-C73:** a guarda fica no `Store`; chamar o livro de recursos direto passa por fora (mesmo processo, não é fronteira). Ações `delete`, `spawn` e `call` só têm checagem de estado.
- **P-E63:** ainda sobram ~100 ms de importação por comando.
- **P-P81:** o caminho do passo continua sendo informado pelo worker; não há observação real do sistema de arquivos (isso é do Landlock e do broker). Planos antigos com caminho relativo passam a valer a partir do projeto.
- **P-G80:** só vale no modo estrito; o papel continua autodeclarado e quem tem a conta do SO apaga o arquivo direto (D16). Concessões emitidas antes precisam incluir `resource_compensate` para essa ação. Aplica com ou sem P-K79 (deslocamento de linhas apenas). Custo não medido (uma consulta a mais, só com `authorized=True`).
- **P-T78:** o `mcp` falta no 3.11 e no 3.12 deste host, então os testes de P-H60 e P-H65 são pulados lá; só rodam no 3.13.
- **P-L75:** só a telemetria; o primeiro uso no processo paga os ~12 ms; no MCP de processo vivo o ganho some depois da primeira chamada; o resto de D32-1 continua sem patch.

**Fica para o Maxx decidir:**
- o teto do P-C29;
- os valores do P-A46;
- os formatos do P-T49 e do P-T50;
- a saída 0 depois de um pedido de cancelamento;
- o custo às leves no despachante;
- adotar ou não o modo estrito.

## 13. Commits, hashes e reprodução

**Bases:**
- main 66b1190
- alpha.2 89f3b4f
- PROBATIO 002: main + I1-verified + I2-migration + D-reconcile-v2

Nenhum commit novo foi feito em nenhum repositório. As árvores de pesquisa não são git; os patches foram gerados com `diff -u`.

**Árvores usadas** (em `/home/claude`, que não persiste):

| Árvore | Conteúdo |
|---|---|
| `m` | main |
| `a2` | alpha.2 |
| `mi` | PROBATIO 002 |
| `mint` | main com 16 correções |
| `a2int53` | alpha.2 com 16 correções |
| `miint` | PROBATIO com 19 correções |
| `miintf54` | `miint` mais P-F54 |
| `*_full` | cada integrada mais P-D57, P-D57.1, P-H59, P-H60, P-H60.1 e P-E63 |
| `*_full65` | cada `_full` mais P-H65 |
| `*_full66` | cada `_full65` mais P-H66 |
| `*_full68` | cada `_full66` mais P-I68 |
| `*_full69` | cada `_full68` mais P-R69 |
| `*_full70` | cada `_full69` mais P-F70 |
| `*_full71` | cada `_full70` mais P-D71 |
| `*_full72` | cada `_full71` mais P-L72 (na família PROBATIO, a variante `_probatio`) |
| `*_full73` | cada `_full72` mais P-C73 |
| `*_full75` | cada `_full73` mais P-L75 (não existe `_full74`: DUET-074 não tem patch); P-T78 foi aplicado depois nessas mesmas árvores (só testes) |
| `*_full79` | cada `_full75` (com P-T78) mais P-K79 |
| `*_full80` | cada `_full79` mais P-G80 (na família PROBATIO, a variante `_probatio`) |
| `*_full81` | cada `_full80` mais P-P81 |
| `m_p81`, `a2_p81`, `mi_p81` | main, alpha.2 e PROBATIO 002 puras mais `P-P81_mission_only` |
| `*_full82` | cada `_full81` mais P-B82 |
| `m_p82`, `a2_p82`, `mi_p82` | cada `*_p81` mais P-B82 |
| `*_full83`, `m_p83`, `a2_p83`, `mi_p83` | cada `_full82` ou `_p82` mais P-L83 |
| `*_full84`, `m_p84`, `a2_p84`, `mi_p84` | cada `_full83` ou `_p83` mais P-S84 e P-R84 |
| `*_full85`, `m_p85`, `a2_p85`, `mi_p85` | cada `_full84` ou `_p84` mais P-U85 |
| `*_full86`, `m_p86`, `a2_p86`, `mi_p86` | cada `_full85` ou `_p85` mais P-X86 (família PROBATIO com `P-X86_learning_mi.patch`) |
| `*_full87`, `m_p87`, `a2_p87`, `mi_p87` | cada `_full86` ou `_p86` mais P-V87 (o mesmo patch nas três famílias) |
| `*_full88`, `m_p88`, `a2_p88`, `mi_p88` | cada `_full87` ou `_p87` mais P-W88 (`P-W88_streaming_main.patch` nas famílias main e mi, `P-W88_streaming_alpha2.patch` na alpha.2) |
| `*_full89`, `m_p89`, `a2_p89`, `mi_p89` | cada `_full88` ou `_p88` mais P-Y89 (`P-Y89_insights.patch` nas nove; `P-Y89_cli_estrito.patch` só nas integradas) |
| `*_full90`, `m_p90`, `a2_p90`, `mi_p90` | cada `_full89` ou `_p89` mais P-Z90 (`P-Z90_reconstruction.patch` nas nove; `P-Z90_cli_U34.patch` só nas integradas) |
| `*_full91`, `m_p91`, `a2_p91`, `mi_p91` | cada `_full90` ou `_p90` mais P-E91 (`P-E91_experience.patch` nas nove; `P-E91_storage_H59.patch` só nas integradas) |
| `*_full92`, `m_p92`, `a2_p92`, `mi_p92` | cada `_full91` ou `_p91` mais P-V92 (`P-V92_verifier.patch` nas nove) |
| `*_full93`, `m_p93`, `a2_p93`, `mi_p93` | cada `_full92` ou `_p92` mais P-A93 (`P-A93_manifest_auth.patch` nas nove) |
| `*_full94`, `m_p94`, `a2_p94`, `mi_p94` | cada `_93` mais P-W94 (`P-W94_worker_audit.patch` nas nove) |
| `*_full95`, `m_p95`, `a2_p95`, `mi_p95` | cada `_94` mais P-F95 (`P-F95_landlock_ipc.patch` nas nove) |
| `*_full96`, `m_p96`, `a2_p96`, `mi_p96` | cada `_95` mais P-B96 (`P-B96_budget_fence.patch` nas nove) |
| `*_full97`, `m_p97`, `a2_p97`, `mi_p97` | cada `_96` mais P-S97 (`P-S97_security_oracle.patch` nas nove) |
| `*_full98`, `m_p98`, `a2_p98`, `mi_p98` | cada `_97` mais P-M98 (`P-M98_telemetry_metrics.patch` nas nove) |
| `*_full99`, `m_p99`, `a2_p99`, `mi_p99` | cada `_98` mais P-G99 (`P-G99_plan_revisions.patch` nas nove) |
| `*_full100`, `m_p100`, `a2_p100`, `mi_p100` | cada `_99` mais P-C100 (`P-C100_headless_contract.patch` nas nove) |
| `*_full101`, `m_p101`, `a2_p101`, `mi_p101` | cada `_100` mais P-U101 (`P-U101_worker_usage.patch` nas puras, `P-U101_worker_usage_on_int.patch` nas integradas) |
| `miintf54_full102`, `mi_p102` | cada `_101` do PROBATIO 002 mais P-N102 (`P-N102_knowledge_switch_scope.patch`) |
| `*_full103`, `m_p103`, `a2_p103`, `mi_p103` | a árvore mais nova de cada família (`*_full101`, `a2int53_full101`, `miintf54_full102`, `m_p101`, `a2_p101`, `mi_p102`) mais P-E103 (`P-E103_export_no_symlink.patch`) |
| `*_full104`, `m_p104`, `a2_p104`, `mi_p104` | cada `_103` mais P-R104 (`P-R104_scrub_key_bounds.patch` nas seis; `P-R104_storage_on_int.patch` também nas integradas) |

**Hashes:** sha256 de cada patch em `data/SHA256SUMS_patches.txt` e de cada teste em `data/SHA256SUMS_tests.txt`.

**Impressão digital das listas de falhas** (`grep "^FAILED" f | sed 's/ - .*//' | sort | md5sum`): main e alpha.2 `64aa1166…`; família PROBATIO `7b771646…`. Ficaram iguais em todas as árvores integradas.

**Reproduzir uma árvore integrada:**
1. Partir de um checkout de main 66b1190.
2. Aplicar os patches na ordem de `scripts/d53_stack.sh`, depois P-D57, P-D57.1, P-H59+H60.1_on_mint, P-E63, P-H65, P-H66, P-I68, P-R69, P-F70, P-D71, P-L72, P-C73, P-L75, P-T78, P-G80, P-P81, P-B82, P-L83, P-S84, P-R84, P-U85, P-X86, P-V87, P-W88, P-Y89, P-Z90, P-E91, P-V92, P-A93, P-W94, P-F95, P-S97, P-M98, P-G99, P-C100, P-U101, P-N102 (só na árvore do PROBATIO 002), P-E103, P-R104 (depois de P-U85 e, nas integradas, de P-S37), P-B96 (se aceito) e, se adotado, P-K79 (cada um com `patch -p1 --dry-run` antes).
3. Rodar a suíte: `PYTHONPATH=$PWD/src python3 -m pytest -q -p no:cacheprovider tests`.

**Reproduzir um experimento:** cada missão cita o script e a semente em `RELATORIO_MISSOES.md`. Os dados brutos ficam em `data/dNN/`.

**Onde está guardado:** `/mnt/project-files/veritas-externa-001/`, armazenamento privado do projeto. Há também um pacote compactado entregue pela tarefa do Duet. Nada foi sincronizado com o GitHub, porque o repositório estava público em 04:24Z. Quando ele ficar privado, a sincronização espera a confirmação do Maxx.
