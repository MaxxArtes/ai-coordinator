"""DUET-088: a limpeza do fluxo de saída dos workers (streaming.SafeStreamConsumer).

Uso: python3 -I -B e88_streaming.py <raiz_da_arvore> [rotulo]  -> uma linha JSON por medição.
Um processo filho real devolve no stdout o que recebe no stdin; o consumidor do coordenador lê,
limpa, grava o log em disco e entrega a prévia, como em cli.py. Depois a resposta é extraída com
cli.response_text, como o coordenador faz.
E1: os 30 segredos e as 10 frases comuns do DUET-085, em blocos de 4096 (padrão) e de 7 caracteres.
E2: integridade: respostas com código comum, entregues como JSON do claude e como texto do agy.
E3: tamanho: respostas de 10 mil a 2 milhões de caracteres.
Todos os segredos são inventados.
"""
import json
import os
import subprocess
import sys
import tempfile

root = sys.argv[1].rstrip("/")
LABEL = sys.argv[2] if len(sys.argv) > 2 else root.split("/")[-1]
sys.path.insert(0, root + "/src")
from ai_coordinator.cli import response_text  # noqa: E402
from ai_coordinator.streaming import SafeStreamConsumer  # noqa: E402

# Corpus do DUET-085 (mesmo arquivo, só a parte de dados).
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "e85_scrub_corpus.py"), encoding="utf-8").read()
_ns = {"sys": sys, "json": json}
exec(_src.split("\ndef get(")[0].replace("LABEL = sys.argv[1]", "LABEL = ''"), _ns)
SECRETS, BENIGN, classify = _ns["SECRETS"], _ns["BENIGN"], _ns["classify"]

TMP = tempfile.mkdtemp(prefix="e88_")
ECHO = [sys.executable, "-I", "-c", "import sys; sys.stdout.write(sys.stdin.read()); sys.stdout.flush()"]


def run(text, chunk=4096):
    out_log = os.path.join(TMP, "out.log")
    err_log = os.path.join(TMP, "err.log")
    c = SafeStreamConsumer(stdout_path=out_log, stderr_path=err_log, chunk_size=chunk)
    p = subprocess.Popen(ECHO, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8")
    r = c.consume(p, timeout_seconds=60, stdin_data=text)
    with open(out_log, encoding="utf-8") as f:
        disco = f.read()
    return r, disco


def resposta(client, r):
    """Como o cli.py: com P-W88 usa a saída crua e falha se ela passou do limite."""
    if getattr(r, "raw_truncated", False):
        return None
    texto = r.raw_stdout if getattr(r, "raw_stdout", None) is not None else r.stdout
    return response_text(client, texto, None)


def emit(**kw):
    print(json.dumps({"arvore": LABEL, **kw}, ensure_ascii=False))


# E1
for chunk in (4096, 7):
    for sid, text, secret in SECRETS:
        r, disco = run(text + "\n", chunk)
        emit(e="E1", bloco=chunk, item=sid, disco=classify(disco, secret), previa=classify(r.stdout, secret))
    for bid, text in BENIGN:
        r, disco = run(text + "\n", chunk)
        emit(e="E1", bloco=chunk, item=bid, frase="intacta" if r.stdout == text + "\n" else "alterada",
             saida=r.stdout.rstrip("\n")[:120])

# E2
CODE = [
    ("C1", "token = self.auth.verify(request)\nreturn token\n"),
    ("C2", "def login(password: str) -> bool:\n    return check(password)\n"),
    ("C3", 'api_key = os.environ["API_KEY"]\n'),
    ("C4", 'DATABASE_URL = f"postgresql://app:{senha_do_cofre}@db:5432/app"\n'),
    ("C5", "secret: ${{ secrets.DEPLOY_KEY }}\n"),
    ("C6", 'log.info("token: %s", mascarar(tok))\n'),
    ("C7", 'pw = "password=hunter22\\"x"\nprint(pw)\n'),
    ("C8", "Para trocar a senha: abra Configurações > Conta.\n"),
    ("C9", "x = 1\nfor i in range(10):\n    x += i\n"),
    ("C10", "SELECT token, secret FROM sessoes WHERE id = :id;\n"),
]
for cid, code in CODE:
    for client in ("claude", "agy"):
        payload = json.dumps({"type": "result", "is_error": False, "result": code}) if client == "claude" else code
        r, _ = run(payload)
        got = resposta(client, r)
        res = "falha_explicita" if got is None else "igual" if got.strip() == code.strip() else ("perdida" if not got else "alterada")
        emit(e="E2", item=cid, cliente=client, resposta=res, obtida=got[:160])

# E3
import time  # noqa: E402
for n in (10_000, 60_000, 70_000, 200_000, 2_000_000, 9_000_000):
    linha = "linha de resposta util 0123456789\n"
    body = (linha * (n // len(linha) + 1))[:n]
    for client in ("claude", "agy"):
        payload = json.dumps({"type": "result", "is_error": False, "result": body}) if client == "claude" else body
        t0 = time.perf_counter()
        r, disco = run(payload)
        seg = round(time.perf_counter() - t0, 3)
        got = resposta(client, r)
        emit(e="E3", tamanho=n, cliente=client, recebida=None if got is None else len(got), segundos=seg,
             resposta="falha_explicita" if got is None else ("igual" if got.strip() == body.strip() else ("perdida" if not got else "cortada")),
             previa=len(r.stdout), disco=len(disco), truncado=r.truncated)
