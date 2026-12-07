# Matriz de decisões

| Decisão | Estado | Evidência e limite |
|---|---|---|
| Experimentar Python residente nos hooks | Prioritária para sombra | P95 quente comparável. Reinício, fila e isolamento ainda precisam de evidência. |
| Migrar Core para Rust ou Go | Sem fundamento no recorte | Vantagem fria e RSS menores não estabelecem benefício de reescrita. |
| Separar leitura de confirmação de execução | Prioritária | Read-only em dois SQLite e 15 testes de laboratório. Efeitos externos não mediados continuam indeterminados. |
| Abrir escrita após sair o processo lançador | Rejeitada | Descendente pode continuar vivo. A fixture Linux não substitui verificação de toda árvore no Supervisor. |
| Usar EDF simples para urgências atrasadas | Condicionada | Urgências inviáveis degradaram prazos. Feasibility e espera precisam de revisão em cargas novas. |
| Integrar modelo de decisão aprendido | Sombra | Resultados sintéticos sob drift. Invariantes e governança permanecem fixos. |
| Registro consultivo de compatibilidade no Core | A para especificação e telemetria, B para integração | Evidência local reportada e 13 relatos upstream triados. Risco de atribuição incorreta; exigir procedência, validade, rollback e confirmação. 4D.5.3–4D.5.8. |
| Deduplicação simultânea com chave completa | B para sombra | WPS‑01, 32 sementes por cenário. Ganho em duplicatas, ausência de efeito em pedidos distintos; validar domínio de autoridade e concorrência. 4D.5.3. |
| Teto único como proteção completa | E | WPS‑01 perdeu 53–82 revisões legítimas sob rajada de pedidos distintos sem reentrada. Controle de segurança segue necessário; medir justiça e prazos. 4D.5.3. |
| Limite por missão com reentrada | B para sombra em 4D.5.3 | WPS‑02 protege missões menores com perda de vazão geral e mais tentativas. Reversível como política experimental. Antes de integração, testar teto emprestável, prazos e múltiplas missões pesadas. |
