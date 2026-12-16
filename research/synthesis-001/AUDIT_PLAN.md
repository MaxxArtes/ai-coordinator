# Plano de auditoria independente (SYNTHESIS 001)

Objetivo: alguém que não escreveu as pesquisas confirma ou derruba as afirmações de `data/evidence_ledger.csv`.

## Quem
Um revisor diferente do autor (humano ou outro agente, como Codex ou AGY, sob aprovação do Maxx). O autor não participa da execução, só responde perguntas por escrito.

## Como
1. **Integridade:** `python3 -I scripts/check_ledger.py data/evidence_ledger.csv <clone>` confirma que cada commit está na sua branch. Para cada branch de pesquisa, `git diff --stat <base>..<branch>` deve mostrar mudanças só em `research/` (exceto patches entregues como arquivos).
2. **Reprodução:** em checkout limpo, rodar os scripts e testes de cada missão com as sementes registradas; comparar com os dados publicados. Diferença acima de 5% em qualquer número citado marca a afirmação como "não reproduzida".
3. **Poder dos testes:** repetir as ablações e controles negativos (sem idempotência, sem fencing, sem validação, confiar no declarado). Se o controle não falhar, o teste não prova nada.
4. **Classificação:** conferir se cada afirmação está no tipo certo (físico, simulação, documental, pendente). Simulação apresentada como medição é falha grave.
5. **Homologação:** itens marcados pendentes só mudam de estado com execução registrada na plataforma certa (alpha.3, Windows, macOS), com versão exata, data e dados.

## Saída
Uma tabela por afirmação: reproduzida, não reproduzida, mal classificada, ou não verificável, com o motivo. Nada muda no percentual oficial sem decisão do Maxx.
