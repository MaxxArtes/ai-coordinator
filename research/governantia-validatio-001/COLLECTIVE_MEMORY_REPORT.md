# Memória coletiva

O CP-006 EXPLORATIO confirmou idempotência da alpha.2 por chave e reconciliação, mas a repetição devolve metadados sem corpo. Em fixture, digest completo verificou até 16 KiB. Em SQLite experimental a publicação atômica já eliminou estados intermediários no CP-005. A presente missão reusa essas evidências e acrescenta SE-01, que recusou seis reusos indevidos e aceitou o único caso com autorização, versão, domínio e proof consistentes. VA-02 quantificou redução de bytes da referência recuperável.

Produto ainda precisa vincular digest canônico completo, tamanho e versão ao artefato retido, publicar associação e prova transacionalmente ou usar outbox, e revalidar autorização do leitor. Memória individual, cache, compartilhamento e proveniência devem ser comparados com a mesma tarefa e relógio. Validade temporal e escopo são precondições independentes; conhecimento obsoleto ou inconclusivo fica como hipótese. Sem chamada a modelos, persistência multi-modelo ou eficácia de aprendizagem real permanecem desconhecidas.

## Atualização CP-004

CM-02 mediu 0 erros do verificador contra mediana de 151 respostas incorretas do cache simples. Com recomputação barata, verificar foi mais caro. Definir custo de referência por cenário. [Resultados e limites](CP004_RESULTS.md)

## Atualização CP-005

CM-03 revalidou escopo, revisão e evidência no momento da entrega, em sessão diferente. Eliminou recomputação em 40% dos casos autorizados, com benefício temporal condicionado ao custo da tarefa. [Evidências](CP005_RESULTS.md)
