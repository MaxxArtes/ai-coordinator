# SECURITAS · experimentos e escopo

GV-01/GV-03 tiveram zero eventos indevidos nos rastros auditados. Os controles negativos rejeitaram efeito sem reserva, sobrecapacidade e revisão concorrente. SE-01 teve uma entrega correta e seis recusas no SQLite sintético, incluindo grant revogado, versão obsoleta, domínio divergente, ausência de prova, resultado divergente e string se declarando autorizada. A autorização é entrada confiável, não saída de ferramenta ou Predictor. Dados nunca são interpretados como comandos pelo protótipo.

O Core dirigido teve 59 aprovações e três skips. REMOTE LAB 002 documenta testes físicos anteriores de contenção local, interrupção de descendentes e mediador restrito, sem reexecução de código privilegiado neste ambiente. Trânsito de segredos e retenção precisam de análise de dados e de implantação do produto, com tokens de teste e redaction verificado. Junctions, integração concorrente supervisor→mediador, recuperação física de órfãos, canal real, sessão ativa, cadeia de distribuição/SBOM e dependências em produção seguem não homologados aqui. Regressões em conjunto requerem ambiente Windows e Linux apropriado e artefatos exatos da candidata.

O tratamento para evidência obrigatória desconhecida é manter a operação suspensa, não reenviar nem liberar reserva por timeout apenas. Revisão com incerteza material >20% continua sob política humana vigente. Debito de duração de reserva deve ser observado separadamente do resultado.

GV-04 confirma composição real de gate de aprovação, Oracle e Ledger para ativação de revisão em α2 pública. Predictor alternou a recomendação mantendo os mesmos bloqueios. A execução autorizada foi apenas ativação de registro em bancos descartáveis, sem efeitos externos ou worker ativo.

## Atualização CP-004

GV-05 manteve o mesmo Oracle/Ledger e passou verificação de cada rastro. Evidência local relatada de Windows não foi reproduzida. Solicitar confirmação de commit, ambiente, dump restrito e escopo do teste antes de mudar o gate. [Resultados e limites](CP004_RESULTS.md)
