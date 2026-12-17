"""Aplica P-V87 em availability.py (igual nas nove árvores).

Uso: python3 apply_v87.py <raiz_da_arvore>
1. Códigos HTTP só contam com contexto ("HTTP 429", "status: 403", "error 401", "code 404"
   ou no início da mensagem); "401 passed" ou "4290 rows" deixam de ser erro de provedor.
2. A primeira linha livre do worker ("Worker exit=N: ...") mantém o escopo (codex e agy só
   falam por ela, inclusive de cota), mas o bloqueio dura no máximo 300 s.
3. "Invalid API key" e "Please run /login" passam a ser autenticação.
4. Retry-After informado vale até max(espera padrão do tipo, 3600 s), não mais até 24 h.
"""
import sys

path = sys.argv[1].rstrip("/") + "/src/ai_coordinator/availability.py"
s = open(path, encoding="utf-8").read()
if "P-V87" in s:
    sys.exit("P-V87 ja aplicado")


def rep(a, b):
    global s
    assert s.count(a) == 1, a
    s = s.replace(a, b)


rep('''    msg_lower = msg_raw.lower()
''', '''    msg_lower = msg_raw.lower()
    # P-V87: codigo HTTP so com contexto, nunca como pedaco de outro numero ou contagem
    codes = set(_HTTP_CODE_V87.findall(msg_lower))
''')
rep('''        "429" in msg_lower
''', '''        "429" in codes
''')
rep('''        "401" in msg_lower
        or "authentication" in msg_lower
        or "invalid key" in msg_lower
''', '''        "401" in codes
        or "authentication" in msg_lower
        or "invalid key" in msg_lower
        or "invalid api key" in msg_lower
        or "invalid x-api-key" in msg_lower
        or "please run /login" in msg_lower
''')
rep('''        bool(re.search(r"\\b403\\b", msg_lower))
''', '''        "403" in codes
''')
rep('''        "404" in msg_lower
''', '''        "404" in codes
''')
rep('''                cooldown = max(0.0, min(86400.0, float(retry_after)))
''', '''                # P-V87: Retry-After vem da saida do worker; limite de max(padrao do tipo, 1 h)
                cooldown = max(0.0, min(max(3600.0, float(info["cooldown"])), float(retry_after)))
''')
rep('''class Health:
''', '''# P-V87: "HTTP 429", "http/1.1 404", "status: 403", "statuscode 401", "error 401", "code=429" ou no inicio.
_HTTP_CODE_V87 = re.compile(
    r"(?:^\\s*|\\bhttp(?:/\\d(?:\\.\\d)?)?\\b[^0-9a-z]{0,12}(?:status[^0-9a-z]{0,3})?"
    r"|\\bstatus(?:code|_code)?\\b[^0-9a-z]{0,3}|\\berror\\b[^0-9a-z]{0,3}|\\bcode\\b[^0-9a-z]{0,3})"
    r"(4\\d\\d|5\\d\\d)(?![0-9])"
)

_classify_antes_v87 = classify


def classify(client: str, model: str, message: str) -> Dict[str, Any]:
    """P-V87: a primeira linha livre do worker bloqueia no maximo 300 s (escopo mantido)."""
    info = _classify_antes_v87(client, model, message)
    if str(message or "").lstrip().startswith("Worker exit="):
        info = {**info, "cooldown": min(int(info["cooldown"]), 300)}
    return info


class Health:
''')
open(path, "w", encoding="utf-8").write(s)
print("ok", path)
