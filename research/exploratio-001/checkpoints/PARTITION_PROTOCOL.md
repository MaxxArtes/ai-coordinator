# Protocolo prévio · particionar em vez de copiar índice

Holdout de tamanho, novas sementes 44700–44703 e 24.000, 120.000, 480.000 linhas. Comparar índice único, quatro índices replicados e partição por chave enviada uma vez para cada processo. Incluir serialização, alocação e supervisão de pool nos medidores. Adotar somente se houver ganho de tempo mediano frente ao índice único em pelo menos uma escala, além de relatar CPU e picos de RSS por processo. Nenhum tamanho desta faixa pressupõe aceleração.
