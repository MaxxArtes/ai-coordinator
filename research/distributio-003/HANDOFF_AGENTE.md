# HANDOFF · DISTRIBUTIO 003

Para reproduzir (Linux, Python 3.13, biblioteca `cryptography`):

    cd research/distributio-003
    python3 -m unittest discover -s tests                      # 15 testes
    (cd ../distributio-002 && python3 -m unittest discover -s tests)   # regressão 15
    cd scripts
    python3 p1_remote_crash.py /tmp/d3w ../data/p1_fixed.json fixed 1,2,3,4,5
    python3 p1_remote_crash.py /tmp/d3w ../data/p1_control.json control 1,2,3,4,5
    python3 p3_product_ledger.py <repo>/src /tmp/d3w ../data/p3_product_ledger.json 1,2,3

Não usar `python3 -I` na descoberta de testes (quebra o import de proto/).
O P3 só lê o código do produto; não grava em `src/`.
Dados brutos em data/ (p1_*.json, p1_*_log.txt, p3_*.json, regression_main_with_patch.txt).
