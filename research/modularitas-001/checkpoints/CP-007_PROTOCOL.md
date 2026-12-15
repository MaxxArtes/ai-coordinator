# CP-007 · Protocolo (M23)

Base CP-006 7a0e20f. Pergunta: as correções apontadas por M12, M14, M20 e M21 cabem no Core atual sem reescrita?

M23 copia a alpha.2 para um diretório temporário e aplica quatro mudanças locais, gravadas como [patch](../prototypes/core_minimal.patch): nomes de manifest_auth e openrouter carregados sob demanda no __init__ (PEP 562); api.py sem importar cli.py ao carregar; padrões do pacote lidos por importlib.resources; Store.open_readonly para consulta. O checkout do produto não é alterado. Medidas, no original e no patch: os 82 testes do Core do M21 em Python 3.11, 3.12, 3.13 e 3.14; criação de tarefa pela API em 3.11; se importar a API carrega CLI e cryptography; carga sob demanda de Ed25519Signer; zipapp com criação e retomada; Store.open_readonly contra API resume, com e sem escritor segurando o banco por 3 s.
