# Arquivos que ficaram fora do GitHub

A proteção contra segredos do GitHub recusou o envio de três arquivos porque eles contêm um token de teste no formato de um token de acesso do GitLab. O token é inventado (criado para testar a limpeza de segredos no DUET-097) e não dá acesso a nada.

Para não contornar a proteção do repositório, os três arquivos ficaram fora desta branch. As cópias completas estão no armazenamento privado do projeto e no pacote entregue na tarefa do Duet.

- `data/d97/sem_patch_base_m.txt` (saída bruta do DUET-097 sem o patch, na main)
- `patches/P-S97_tests.patch` (testes do patch P-S97)
- `tests/test_s97_security_oracle.py` (os mesmos testes, como arquivo)

O dono do repositório pode liberar esse token falso na página de proteção de segredos do GitHub e enviar os três arquivos depois, se quiser o pacote completo aqui.
