# Registro verificável para importar ao painel

IDs de pesquisa, pendentes de mapeamento para o painel oficial. Não são IDs, contagem, pesos ou novos critérios oficiais. O fechamento depende de importar o painel, mapear evidência por commit e revisar aplicabilidade com o responsável.

| ID de pesquisa | Requisito | Estado / evidência | Gate e risco | Ação |
|---|---|---|---|---|
| MOD-R01 | Core sozinho, administração sem agentes | Validado experimentalmente em Linux, M01/M02 | Instalação vendor limpa em todas plataformas e classes sem workers | Aplicar M01 em wheelhouse original |
| MOD-R02 | Interfaces opcionais e independentes | CLI/API verificadas, MCP interno incompleto | Resolver extra e provar transporte sem modificar ponte | Fixar dependências e executar compatibilidade |
| MOD-R03 | Contrato e autoridade central | Divergência resume confirmada; concorrência de checkpoint verificada | Paridade só após semântica comum, erro estável, audit, ownership e fencing | Criar fachada Core com modos explícitos |
| MOD-R04 | Distribuição Python | Wheel, sdist funcional, pip offline laboratório | Sdist reproduzível, fornecedor original, plataforma, ciclo de vida | Normalizar sdist e gerar manifesto |
| MOD-R05 | Distribuição Node/integrações | Plugin empacotado e protótipo de cliente exercitado | Build JS/TS, dependências aprovadas e compatibilidade; navegador não executa subprocesso local | Começar por cliente fino e fixtures |
| MOD-R06 | Versão, esquema e dependências | Versão duplicada medida, RECORD verificado | Build assinado e vínculo commit, artefato, instalação, schema e contrato | Manifesto distinto por release |
| MOD-R07 | Atualização, interrupção e recuperação | Downgrade com tarefa de teste, M05 sintético | Migrador e backup real, interrupção durante migração, reativação de serviço | Homologar staging separado |
| MOD-R08 | Desktop/Web | Arquitetura por fonte, sem build ou e2e nesta rodada | Auditoria de adaptadores, autenticação, eventos e compatibilidade | Reaproveitar componentes React independentes de Tauri |
| MOD-R09 | Portabilidade | Linux 3.12 e 3.13 parcialmente | Cruzar Python suportado, OS e tags, Windows resume e macOS | Matriz CI segregada com campos desconhecidos explícitos |
| MOD-R10 | Segurança da cadeia de pacote | Hash locks e controle de pacote alterado | Assinatura, SBOM original, auditoria de CVE atualizada e mínimo privilégio | Gates de pipeline, preservar SECURITAS |

Critérios que dependem de autenticação remota, múltiplos agentes reais, publicação ou infraestrutura externa foram mantidos como pendências de homologação, sem efeito sobre o denominador. Nenhum item foi declarado não aplicável unilateralmente.
