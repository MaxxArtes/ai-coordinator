# Segurança do Core

- O ToolBroker preserva HMAC, expiração, revogação, escopo e consumo atômico no SQLite. O token exige vínculo entre identificador e payload autenticado. A ausência de registro persistente exige reemissão.
- A reconciliação distingue erro de consulta de ausência de processo e mantém execuções indeterminadas no estado `identity_unknown`. A inspeção local não termina processos com identidade desconhecida.
- Leituras de arquivo e diretório passam pelos limites na origem e pelas verificações do workspace e do diretório privado. A confirmação de vínculo forte com o objeto aberto segue como frente de auditoria separada.
- O mediador privilegiado do laboratório permanece isolado. Não houve execução privilegiada nesta validação.
