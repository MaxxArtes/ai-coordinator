# Remediação estrutural (NEW-03, DEF-03, DEF-06, DEF-08, DEF-14, DEF-16, DEF-17, DEF-19, DEF-26)

Detalhes e números em `checkpoints/CP-002.md`.

| Item | Mecanismo | Correção | Classificação |
|---|---|---|---|
| NEW-03 | Espelho `state.json` dentro do commit: falha no espelho vira erro com revisão já gravada; espelho lento sobrescreve o novo | Espelho pós-commit, monotônico, com trava de arquivo e novas tentativas | Comprovada (Linux); Windows depende de homologação |
| DEF-03 | Descendentes com `setsid` ou duplo fork sobrevivem; espera de grupo presa pelo líder zumbi | Detectar grupo só de zumbis (2,0 s → 0,002 s); subreaper (0 sobreviventes, fora do produto) | Espera comprovada; contenção parcial |
| DEF-06 | Sessão aberta na revisão 1 continua operando na revisão 2 | Cerca de revisão em `_call` | Promissora (decisão de produto) |
| DEF-08 | Homologação Linux | Suíte Linux como evidência | Parcial; critérios não encontrados |
| DEF-14 | Ponte concorrente | Invariantes já corretas (20 cobradas, 380 deduplicadas); dano vinha de DEF-16/17 | Comprovada; queda entre cobrança e registro Promissora |
| DEF-16/17 | Uma conexão `sqlite3` dividida entre threads; leituras sem trava; fechamento concorrente | `_GuardedConnection` sob o lock do Store + `Store.close()` | Comprovada (Linux) |
| DEF-19, DEF-26 | Sem definição | — | Bloqueados |

O Core não foi reescrito: os patches somam poucas dezenas de linhas cada e passam a suíte completa.
