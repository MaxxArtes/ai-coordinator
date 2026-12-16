# USABILITAS 001 — Facilidade de uso do AI Coordinator (DUET-012)

Padrão PROBATIO. Base: `main` 66b1190 (v0.6.1-alpha.53). A alpha.3 do Coordinator não existe no remoto:
**bloqueio registrado, nenhuma compatibilidade com alpha.3 é declarada.** Nada foi promovido, nada em
produção mudou, nenhuma API paga nem agente real foi usado.

## Tipos de evidência (separados)

| Evidência | O que é | Onde |
|---|---|---|
| Medição física | CLI real da main executada 3× em diretório temporário: comandos, ids, opções, saída, tempo de parede, 9 erros induzidos, teste de autorização | `scripts/p1_baseline_cli.py`, `data/p1_baseline_cli.json` |
| Protótipo funcional (simulado) | Fachada `duet` sobre adaptadores simulados (relógio, identidade, ambiente, coordenador) | `proto/duet_ux.py` |
| Simulação | Fuzz de autorização (50 sementes × 3000 operações) com controle negativo; modelo de tempo e erro de uso (KLM simplificado) com 3 personas e sensibilidade | `proto/authfuzz.py`, `scripts/p2_compare.py`, `data/p2_summary.json` |
| Patch + regressão | Correção de defeito físico encontrado, teste que falha sem o patch e passa com ele, suíte completa da main | `patches/0001-recover-missing-pid.patch`, `data/regression_main_with_patch.txt` |
| Agentes reais, validação integrada, auditoria independente, homologação | **Não feitos.** | — |

## Achados físicos na CLI real (main 66b1190)

1. **Defeito de recuperação (corrigido em patch).** `recover` numa execução reservada cujo processo dono morreu e
   que nunca recebeu pid de worker quebra com `TypeError` em `safe_process_alive(None)` (`process.py:1044`).
   É exatamente o caso que a recuperação deveria tratar. Patch de 3 linhas: `pid is None or pid <= 0 → False`.
   O teste de regressão falha sem o patch (TypeError) e passa com ele.
2. **Aprovação sem identidade.** `dag-proposal --resolve approved` funcionou com `AI_COORDINATOR_ROLE=worker`
   (rc 0, status approved) e nenhuma identidade de quem aprovou é gravada. Não há checagem de autorização em
   `resolve_trajectory_proposal`. **Não corrigido aqui** (muda CLI/MCP, fora do escopo); registrado como lacuna
   de segurança para decisão do Maxx.
3. **Mensagens de erro.** Dos 9 erros induzidos, 6 vazam traceback Python ao usuário; 4 desses mais
   `dag-proposal` sem ação (rc 0 e saída vazia) não dizem o que fazer. Os erros do argparse estão bons (rc 2 + uso).
4. **Atrito dos fluxos (rep 0; contagem exata):**

| Fluxo | CLI atual: comandos / ids a copiar / opções / caracteres digitados | Protótipo |
|---|---|---|
| instalar | 3 / 0 / 4 / 92 (saída 3445 caracteres, linha de 125 colunas) | 1 / 0 / 0 / 10 |
| enviar tarefa | 2 / 1 / 4 / 139 | 1 / 0 / 0 / 28 |
| ver estado | 2 / 1 / 2 / 84 | 1 / 0 / 0 / 11 |
| aprovar (lado do usuário) | 2 / 2 ids de 16 hex / 4 / 132 | 2 / código de 6 caracteres digitado 2× / 0 / 54 |
| recuperar | 2 / 3 / 3 / 114 (e quebra, achado 1) | 2 / 0 / 1 / 30 |
| modo ausente | não existe | 2 / 0 / 0 / 25 |

   A saída da CLI atual é JSON cru em todos os fluxos de usuário. Tempo de parede por fluxo: 0,16 a 0,63 s.

## Protótipo `duet` (simulado)

- Comandos: `setup`, `status`, `send`, `approve`, `recover`, `away on|off`. Saída em texto curto, ≤80 colunas,
  sem ANSI, sem desenho de caixa, sem traceback; JSON só com `--json`.
- Aprovação de ação arriscada (apagar, envio externo, gasto, merge, ativar plano): código de 6 caracteres
  derivado do hash da ação exata, uso único, expira em 15 min, exige digitar o código de novo como confirmação e
  só aceita identidade humana vinda do adaptador de identidade (nunca de variável de ambiente).
- Modo ausente: nada arriscado executa; vira resumo para quando o Maxx voltar.
- `recover` pede confirmação explícita antes de interromper execuções órfãs.

## Resultados de simulação

- **Fuzz de autorização:** 50 sementes × 3000 operações (150 mil), atores humano/agente/atacante (agente com o
  nome "maxx"), ações adulteradas, alternância de ausência e avanço de relógio: **0 violações** (56 ações
  arriscadas executadas, 340 aprovações humanas, 16.798 negadas). Controle negativo (`NaiveDuet`, concessão por
  tarefa, qualquer identidade, ignora ausência): **18.705 violações em 10 sementes** — o detector funciona.
- **Tempo e erro de uso (modelo, não medição):** mediana do protótipo menor que a da CLI atual em 18 de 18
  combinações persona × fluxo; por exemplo, aprovar para novato 91,8 s → 38,6 s e taxa de erro 37% → 14%. A
  ordem se mantém em 18/18 com cada parâmetro ×0,5 e ×2. Exceção honesta: no "modo ausente" a CLI atual nem tem
  o fluxo, então a comparação não vale; o protótipo usa 2 comandos ali.
- Parâmetros declarados em `p2_compare.py` (M 1,35 s, K 0,28 s/caractere, erro 5% por id de 16 hex, 2% por código
  de 6, 2% por opção, leitor de tela lê a saída 3× mais devagar). **Nenhum usuário real foi medido.**

## Critérios de aceitação

| Critério | Resultado | Evidência |
|---|---|---|
| 0 execuções arriscadas sem aprovação humana válida | 0/150.000 ops | simulação |
| Controle negativo detecta violações | 18.705 | simulação |
| Saídas do protótipo ≤80 colunas, sem ANSI/traceback | 100% dos fluxos | protótipo |
| Erros da CLI atual acionáveis e sem traceback | 3/9 sem traceback; reprovado | físico |
| `recover` conclui com dono morto e pid nulo | falha na main; passa com patch | físico + teste |
| Aprovação grava identidade e recusa worker | reprovado na main; não corrigido | físico |
| Regressão da main com patch | 1159 passaram, 55 pulados; as mesmas 2 falhas pré-existentes da main (bundle do desktop, sonda de runtime) | físico |
| Testes da pesquisa | 12/12 OK | `data/tests_research_012.txt` |

## Nível de prontidão

- Patch `0001-recover-missing-pid`: **pronto para revisão** (sem flag, porque só troca um crash por "processo
  não está vivo"; aplica e reverte limpo na main 66b1190). Não promovido.
- Fachada `duet`, aprovação por hash, modo ausente: **protótipo simulado**; para integrar, falta ligar os
  adaptadores à Store real, decidir onde mora a identidade humana e cobrir CLI e MCP.
- Lacuna de identidade na aprovação: **pendente de decisão do Maxx** (mexe em CLI/MCP).

## Limitações

- Sem usuários reais; o modelo de tempo é ilustrativo e só confirma a ordem, não os valores.
- O fluxo "enviar" da CLI atual inclui um `step`; o protótipo junta isso num comando.
- Leitor de tela foi modelado por custo de leitura; nenhum leitor de tela real foi testado.
- Sem alpha.3; compatibilidade não declarada.

## Rollback

Nada foi aplicado na main. Para desfazer o patch depois de aplicado:
`git apply -R research/usabilitas-001/patches/0001-recover-missing-pid.patch`.

## Errata (PROBATIO 002, 2026-12-16)

O defeito do `recover` com pid nulo existe na main 66b1190, mas já está corrigido na alpha.2 (89f3b4f). O patch
`0001-recover-missing-pid` só vale para a linha da main e fica redundante se a alpha.2 for integrada.
