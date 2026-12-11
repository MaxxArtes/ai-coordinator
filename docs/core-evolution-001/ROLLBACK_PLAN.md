# Retorno à versão de referência

A branch mantém histórico separado da `main`. Use o checkout `66b1190` ou o runtime `0.6.1` para voltar ao comportamento de referência. Os primeiros commits não exigem migração de esquema. Autorizações rejeitadas por ausência de registro devem ser reemitidas pelo supervisor.

Qualquer promoção futura deve registrar o artefato e o commit, testar a restauração do armazenamento e preservar os logs e os estados das missões em andamento.
