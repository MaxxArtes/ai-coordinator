"""Mutações de P-W88: cada uma desfaz uma parte da correção; os testes devem pegar todas.
Uso: python3 m88_mutations.py <arvore_com_P-W88> <arquivo_de_testes>
Trabalha numa cópia em /tmp/m88mut; a árvore original não é alterada."""
import os
import shutil
import subprocess
import sys

src_tree, tests = sys.argv[1], sys.argv[2]
work = "/tmp/m88mut"
ST = "src/ai_coordinator/streaming.py"
CL = "src/ai_coordinator/cli.py"

M = {
    "M1 sem a lista unica no log": [(ST, '            text = _secret_scrub_w88.scrub_text(text, "[REDACTED]")\n', '            pass\n')],
    "M2 log por bloco, nao por linha": [(ST, '        cut = self.buf.rfind("\\n") + 1\n', '        cut = len(self.buf)\n')],
    "M3 chave privada nao segurada": [(ST, '        if pem != -1 and "PRIVATE KEY" in', '        if False and "PRIVATE KEY" in')],
    "M4 sem saida crua": [(ST, 'raw_stdout="".join(raw["stdout"]),', 'raw_stdout=None,')],
    "M5 sem limite de captura": [(ST, '                        raw["truncated"] = True\n', '                        pass\n')],
    "M6 cli aceita resposta cortada": [(CL, '                    raise ValueError("Invalid output: resposta maior que o limite de captura")\n', '                    pass\n')],
    "M7 cli le a resposta do log limpo": [(CL, 'result = response_text(candidate["client"], answer_out, final)', 'result = response_text(candidate["client"], stdout, final)')],
    "M8 linha gigante cortada sem olhar a chave": [(ST, '            if m:\n                cut = max(0, cut - 256) + m.start()\n', '')],
}

base = {rel: open(os.path.join(src_tree, rel), encoding="utf-8").read() for rel in (ST, CL)}
for nome, trocas in M.items():
    if os.path.exists(work):
        shutil.rmtree(work)
    shutil.copytree(src_tree, work, ignore=shutil.ignore_patterns("__pycache__"))
    s = dict(base)
    for rel, a, b in trocas:
        assert s[rel].count(a) == 1, (nome, a)
        s[rel] = s[rel].replace(a, b)
    for rel in s:
        open(os.path.join(work, rel), "w", encoding="utf-8").write(s[rel])
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", tests],
                       cwd="/tmp", env={**os.environ, "PYTHONPATH": work + "/src", "PYTHONDONTWRITEBYTECODE": "1"},
                       capture_output=True, text=True, timeout=100)
    ult = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    print(f"{nome}: {'PEGA' if r.returncode != 0 else 'ESCAPOU'} ({ult})")
shutil.rmtree(work)
