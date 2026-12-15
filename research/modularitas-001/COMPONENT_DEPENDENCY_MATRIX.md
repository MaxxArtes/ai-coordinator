# Dependências e implantação

| Configuração | Obrigatórias | Opcional ou transitiva | Resultado |
|---|---|---|---|
| Core mínimo, zero agentes | Python ≥3.11, SQLite da plataforma, cryptography≥41 | cffi e pycparser na combinação Linux testada | Instalação limpa 3.12 e administração sem agentes |
| Core + CLI | Core e entry point ai-coordinator | Cliente externo só para operação que o exige | Criação, checkpoint, consulta/reconciliação |
| Biblioteca e API Python | Core | Scripts do consumidor | Import, criação e leitura reais |
| MCP interno | Core + mcp≥2,<3 | SDK deve satisfazer a API importada | Ausente/incompatível no laboratório; callbacks com dublê |
| Core + app externo | Core + transporte | Nosso cliente Node é somente leitura e stdio privado | 24 pares de resposta de rotas, reconexão |
| Core + agentes | Core + agente escolhido ao executar | Só classificação de 0/1/4 executáveis sintéticos nesta rodada | Nenhum agente foi invocado em administração |
| Desktop | React/Tauri e adaptador de transporte | Serviços/bridge conforme operação | Inspeção de código da referência histórica; aplicativo não iniciado |
| Web | Contrato HTTP remoto futuro ou existente verificado na versão alvo | Componentes React reutilizáveis | Arquitetura proposta; browser não executa subprocesso local |
| MCP UNIVERSALIS independente | Projeto e SDK próprios; Core é capacidade opcional | Bridge operacional não usada | Contrato proposto; modo autônomo não homologado pelo laboratório |

Manter pacote Python com extras e artefatos separados para as superfícies que tenham ciclo de vida próprio. Split imediato de Python em CLI/Core e MCP/Python adicionais não tem ganho medido. Restrições de versão do plugin e SDK devem ser conferidas isoladamente; dependências dev JS não pertencem ao Core.

## Atualização CP-006

api.py importa cli.py; mcp só via mcp_server; cryptography carregado no __init__ do pacote; Desktop concentra o host em 2 arquivos e 17 comandos. [M12](data/independence.json) · [M18](data/surface.json)
