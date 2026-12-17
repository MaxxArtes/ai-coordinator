#!/bin/sh
# Imita o comando instalado por pip: o console script "ai-coordinator" chama ai_coordinator.cli:main e sai com o retorno.
exec python3 -P -c "import sys; sys.argv[0]='ai-coordinator'; from ai_coordinator.cli import main; sys.exit(main())" "$@"
