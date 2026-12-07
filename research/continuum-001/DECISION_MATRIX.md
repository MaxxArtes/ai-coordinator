# Matriz de decisões

| Decisão | Estado | Evidência e limite |
|---|---|---|
| Experimentar Python residente nos hooks | Prioritária para sombra | P95 quente comparável. Reinício, fila e isolamento ainda precisam de evidência. |
| Migrar Core para Rust ou Go | Sem fundamento no recorte | Vantagem fria e RSS menores não estabelecem benefício de reescrita. |
| Separar leitura de confirmação de execução | Prioritária | Read-only em dois SQLite e 15 testes de laboratório. Efeitos externos não mediados continuam indeterminados. |
| Abrir escrita após sair o processo lançador | Rejeitada | Descendente pode continuar vivo. A fixture Linux não substitui verificação de toda árvore no Supervisor. |
| Usar EDF simples para urgências atrasadas | Condicionada | Urgências inviáveis degradaram prazos. Feasibility e espera precisam de revisão em cargas novas. |
| Integrar modelo de decisão aprendido | Sombra | Resultados sintéticos sob drift. Invariantes e governança permanecem fixos. |
