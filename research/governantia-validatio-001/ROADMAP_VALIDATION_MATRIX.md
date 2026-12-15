# Matriz de validação do roadmap

Os nomes seguem a lista fornecida. **Denominadores oficiais ausentes ficam como não recuperados**. 15/15 e 16/16 são a referência local informada, sem auditoria do painel ou do commit local. Não alteramos percentuais. Os gates abaixo são propostas para preencher lacunas e devem ser conferidos contra o painel oficial antes de qualquer promoção.

| Dimensão | Denominador | Evidência e estado | Pendente de desenvolvimento/teste | Gate proposto e ambiente |
|---|---|---|---|---|
| 1. Correções estruturais conhecidas | 15, informado | 15/15 reportado; FIRMITAS anterior tinha escopo de 13 correções | Registro oficial e diffs alpha.3 | Cada ID com fix, teste negativo e regressão na candidata. Local. |
| 2. Estabilidade do Core | 16, informado | 16/16 reportado; FIRMITAS anterior perdeu p99; 59 testes dirigidos públicos | Medição p99 com perfil da FIRMITAS, revisão segura, encerramento e recuperação real | Recontar 16 critérios originais no ambiente autorizado. Cloud cobre regressão dirigida, SQLite. |
| 3. Segurança | Não recuperado | Gates alpha.2 e SE-01/GV; laboratório remoto histórico | Coexistência de autorização, cota, supervisor e backend no mesmo teste; cadeia | Zero violações críticas, matriz de ameaças em dois backends reais e evidência de revisão. |
| 4. Compatibilidade com agentes | Não recuperado | Matriz pública separa suportado/empacotado/documentado. Claude real em α2 histórico | Codex/AGY/OpenCode/Gemini por binário e SO; falso disponível na 0.6.1 reportado | Plan/run/cancel/recover e contabilidade por destino habilitado, aceitos localmente. |
| 5. Ponte MCP | Não recuperado | 2.4.0 e 19 ferramentas documentadas, operação reportada localmente | Run/recover dos workers; integração física local independente | Prova de operação e recuperação sem reexecução para cada perfil; revisão humana intacta. |
| 6. Eficiência computacional | Não recuperado | VA-01/03: lote ajuda throughput, piora p99 local, leitor retém WAL | Medir janela de flush, memória agregada, cauda e idle em carga representativa | Ganho pareado sem regressão em correção, durabilidade e latência crítica. |
| 7. Eficiência global de tokens | Não recuperado | QB002 público e EFFICIENCY: resultados mistos e overhead por turnos; VA-02 mede bytes | Campanha real pareada com gates de qualidade e tempo | Três objetivos aprovados sob protocolo de provedor, sem efeito de seleção; Cloud fixture não encerra. |
| 8. Memória coletiva | Não recuperado | EXPLORATIO: digest e atomicidade experimentais. Repetição alpha.2 sem conteúdo | Envelope, retenção, revogação e provas entre sessões/modelos | Reusar em tarefa autorizada e negar todos os casos obsoletos e fora de escopo. |
| 9. Inteligência adaptativa | Não recuperado | Predictor existente, F reprovou limiar; separação de autoridades demonstrada no modelo | Calibração em holdout, revisão autorizada, controle de loops e fencing real | Ganho repetível versus determinístico e zero violações; validar intervenção. |
| 10. Processamento distribuído | Não recuperado | REMOTE LAB histórico, GV-02 virtual 1–32 | Execução de workers reais com versão exata, leases, reconciliação e limite de rede | Piloto 1–4 autorizados e depois escalonar; zero duplicação/escrita velha. |
| 11. Modularidade e distribuição | Não recuperado | API Python, CLI, MCP stdio e plugins com empacotamento documentado | SDK JS/TS público, contrato Web, Docker completo e parity | Instalação limpa por artefato e testes de autorização/paridade nos artefatos suportados. |
| 12. Facilidade de instalação e utilização comercial | Não recuperado | Build Python/CLI documentado, Desktop isolado; licença da candidata PolyForm Noncommercial | Fluxo limpo, atualização/remoção, suporte, decisão sobre licenciamento | Acceptance guiado e rollback em alvo limpo; comercialização depende da política do titular. |

HUMANITAS é trilha do próximo ciclo. Sem linha ou pontuação adicional.

GV-04 acrescenta evidência às dimensões 2, 3 e 9: a separação GOV-078 já opera no gate de revisão da alpha.2 pública em oito fixtures, mas não resolve o gate de capacidade no backend produtivo.

## Atualização CP-004

CP-004 atualiza as evidências das mesmas 12 dimensões, preservando denominadores e critérios do painel. Os 16/16 reportados em cada conjunto local, os 18 critérios de segurança e os 20/21 adversariais aguardam reconciliação documental e por versão. [Resultados e limites](CP004_RESULTS.md)
