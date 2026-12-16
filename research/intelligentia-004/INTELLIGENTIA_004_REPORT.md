# INTELLIGENTIA 004: contexto sob orçamento de bytes com memória verificada

Fila: DUET-006. Base: `research/cloud/intelligentia-003` (222f8fd). Código medido: `ai_coordinator` de alpha.2 (89f3b4f), 44 arquivos, 1.235 fatos extraídos pelo oráculo AST da INTELLIGENTIA 001.
Natureza: **simulação offline** em cópias reais dos arquivos, com edições reais nos arquivos. Nenhum modelo foi chamado. **Tokens não foram medidos**: onde aparecem, são estimativa bytes/4. Nada foi validado na alpha.3, no Windows ou no macOS.

## Resultado em uma linha
Montar o contexto com faixas exatas sob orçamento, mais memória verificada presa ao hash da faixa, usa 39% a 60% menos bytes que a recuperação seletiva da 003 e 96% a 99% menos que o mapa completo, com **0 respostas erradas servidas da memória**; os controles sem invalidação ou com "último que escreveu vence" serviram 11 a 95 respostas erradas.

## Desenho (E13)
- 5 sementes, 40 tarefas cada. Cenário normal: tarefas de 1, 3 ou 6 fatos; orçamentos 2, 4, 8 e 16 KB. Cenário de estresse: tarefas de 3, 6 ou 12 fatos; orçamentos 256, 512, 1.024 e 2.048 bytes.
- A cada 3 tarefas, uma edição real num arquivo já visto: cosmética (comentário no fim; muda o sha do arquivo, não o valor) ou de valor (renomeia um parâmetro, muda uma constante). 65 edições por cenário.
- Cerca de 40% dos fatos de cada tarefa repetem fatos já vistos, para a memória ter o que servir.
- Em 10% das escritas, outro agente grava uma observação **não verificada e errada**.
- Braços: `native` (lê o arquivo inteiro, limite superior), `full_map` (mapa de símbolos completo, braço `coord` da 003), `selective` (mapa só dos nomes + faixas, braço da 003), `budgeted_B` (faixas com 2 linhas de margem até o orçamento B, depois ponteiros), `mem_file_sha_B` (memória presa ao sha do arquivo, braço `fast` da 003), `mem_range_hash_B` (memória presa ao hash da faixa, novo), controles `ctrl_mem_no_invalidation` e `ctrl_mem_last_writer`.
- Correção medida contra o oráculo AST no arquivo atual, depois de cada edição.

## Resultados (somas de 5 sementes)

Cenário normal (orçamentos nunca apertam):

| braço | bytes totais | leituras extras | da memória | erradas |
|---|---:|---:|---:|---:|
| full_map | 9.408.238 | 486 | 0 | 0 |
| selective | 199.412 | 0 | 0 | 0 |
| budgeted (qualquer B) | 117.763 | 0 | 0 | 0 |
| mem_file_sha | 85.426 | 0 | 158 | 0 |
| mem_range_hash | 82.100 | 0 | 176 | 0 |
| controle sem invalidação | 79.570 | 0 | 187 | **18** |
| controle último vence | 79.774 | 0 | 187 | **50** |

Cenário de estresse (orçamento aperta):

| braço | bytes totais | leituras extras | da memória | erradas |
|---|---:|---:|---:|---:|
| full_map | 9.643.327 | 1.644 | 0 | 0 |
| selective | 622.231 | 0 | 0 | 0 |
| budgeted 256 / 2048 | 344.154 / 377.156 | 1.440 / 319 | 0 | 0 |
| mem_file_sha 256 / 2048 | 262.255 / 282.294 | 1.059 / 77 | 512 / 554 | 0 |
| mem_range_hash 256 / 2048 | 251.897 / 267.358 | 1.015 / 56 | 575 / 636 | 0 |
| controle sem invalidação (1024) | 254.649 | 416 | 642 | **11** |
| controle último vence (1024) | 255.182 | 417 | 642 | **95** |

Latência de montagem: mediana de 0,2 a 1,4 ms por tarefa em todos os braços (Python, contêiner Linux). Nenhuma tarefa passou do orçamento (`over_budget_tasks` = 0 em todos os braços com orçamento). Dados brutos: `data/e13_context.json`, `data/e13_context_stress.json`, tabelas em `data/e13_*_table.txt`.

## O que cada achado significa
1. **Comprovado (simulação):** tirar o mapa de símbolos do contexto e mandar só as faixas exatas é a maior economia: 41% (normal) a 39% (estresse) menos que a seletiva da 003, sem perder nenhum fato.
2. **Comprovado (simulação):** prender a memória ao hash da faixa em vez do sha do arquivo serve 11% a 15% mais fatos da memória e corta 4% a 27% das leituras extras, com o mesmo zero de erros. Uma edição em outra parte do arquivo não derruba mais a memória.
3. **Comprovado (simulação), negativo para os controles:** sem invalidação a memória serve valores velhos (11 a 18 erros); aceitando o último escritor, a escrita não verificada de outro agente vira resposta (50 a 95 erros). Conflito entre dois valores verificados faz a memória recuar e ler a faixa, o que é o comportamento fail-closed esperado.
4. **Troca, não ganho puro:** orçamento menor dá menos bytes totais, mas 4 a 18 vezes mais leituras extras. Bytes por si só não decidem; cada leitura extra é uma chamada de ferramenta e uma volta do agente. Com 2 KB, a memória por faixa quase zera as leituras (56 em 1.000 fatos).
5. **Parcial:** o braço `native` lendo arquivos inteiros é um limite superior pessimista; o ganho de 99% contra ele não deve ser citado como ganho real sobre o Claude Code, que lê faixas também.

## Limitações
- Tokens reais não medidos; bytes/4 é estimativa. A qualidade medida é "o valor servido bate com o oráculo AST", não a qualidade da resposta de um modelo.
- O oráculo localiza por nome e linha mais próxima; renomear a própria função não foi testado (vira fato novo).
- Fatos de classe grandes e assinaturas com mais de 6 linhas ficaram de fora do corpus da tarefa.
- O controle de escritor errado usa 10% de taxa fixa; não há modelo de agente adversário adaptativo.
- Latência medida só na montagem do contexto, num contêiner, sem disco frio nem Windows.

## Recomendação
Para a implementação: memória com entradas verificadas presas ao hash da faixa (com o sha do arquivo guardado só para auditoria), recusa em conflito, escritas não verificadas nunca servidas, e montagem por faixas exatas com orçamento padrão de 2 KB por tarefa e ponteiros para o resto. Precisa de homologação com um modelo real antes de virar padrão (ver `NEXT_IMPLEMENTATION_INSTRUCTIONS.md`).
