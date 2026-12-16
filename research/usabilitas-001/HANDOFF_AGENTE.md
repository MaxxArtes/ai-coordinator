# Handoff — USABILITAS 001
- Reproduzir medição física: `python3 scripts/p1_baseline_cli.py <repo> data/p1_baseline_cli.json 3`
- Reproduzir simulação: `python3 scripts/p2_compare.py data/p1_baseline_cli.json data`
- Testes: `python3 -m unittest discover -s tests`
- Patch: `patches/0001-recover-missing-pid.patch` (git apply --check passa na main 66b1190; -R também).
