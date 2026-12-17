"""P-R104 (VERITAS EXTERNA 001, DUET-104): limita o numero de partes antes e depois da palavra-chave em secret_scrub._KEY.
Sem limite, um nome encadeado sem segredo ("token-token-...=(") faz _QUOTED e _UNQUOTED testarem todas as divisoes
possiveis e o tempo cresce com o cubo do tamanho. Nas arvores integradas o meu P-S37 tem o mesmo padrao em
storage._SCRUB_PATTERNS; ele recebe o mesmo limite. Cada arquivo ja corrigido e pulado.
Uso: python3 -I -B apply_r104.py <arvore>"""
import sys
from pathlib import Path
p = Path(sys.argv[1]) / "src" / "ai_coordinator" / "secret_scrub.py"
t = p.read_text(encoding="utf-8")
old1 = '_KEY = (r"(?:[a-z0-9]+[_-])*(?:senha|'
new1 = ('# P-R104: no maximo 8 partes antes e 8 depois da palavra-chave; sem limite, um nome encadeado sem segredo\n'
        '# ("token-token-...=(") leva tempo cubico no tamanho do texto (DUET-104).\n'
        '_KEY = (r"(?:[a-z0-9]+[_-]){0,8}(?:senha|')
old2 = 'client[_-]?secret|private[_-]?key|access[_-]?key|authorization|cookie|set-cookie)(?:[_-][a-z0-9]+)*")'
new2 = 'client[_-]?secret|private[_-]?key|access[_-]?key|authorization|cookie|set-cookie)(?:[_-][a-z0-9]+){0,8}")'
if "P-R104" in t:
    print("ja corrigido:", p)
else:
    for o, n in ((old1, new1), (old2, new2)):
        if t.count(o) != 1:
            sys.exit(f"padrao nao encontrado uma vez: {o[:60]!r}")
        t = t.replace(o, n)
    p.write_text(t, encoding="utf-8")
    print("P-R104 aplicado em", p)
s = Path(sys.argv[1]) / "src" / "ai_coordinator" / "storage.py"
st = s.read_text(encoding="utf-8")
old3 = 'r"(?i)\\b((?:[a-z0-9]+[_-])*(?:senha|password|passwd|pwd|secret|api[_-]?key|token)(?:[_-][a-z0-9]+)*)"'
new3 = 'r"(?i)\\b((?:[a-z0-9]+[_-]){0,8}(?:senha|password|passwd|pwd|secret|api[_-]?key|token)(?:[_-][a-z0-9]+){0,8})"'
if st.count(old3) == 1:
    st = st.replace(old3, new3).replace("    # Chave com prefixo/sufixo (DB_PASSWORD, aws_secret_access_key).",
        "    # P-R104: no maximo 8 partes antes e 8 depois (tempo linear; DUET-104).\n    # Chave com prefixo/sufixo (DB_PASSWORD, aws_secret_access_key).", 1)
    s.write_text(st, encoding="utf-8")
    print("P-R104 aplicado em", s)
elif st.count(new3) == 1:
    print("ja corrigido:", s)
else:
    print("storage.py sem o padrao de P-S37 (arvore sem P-S37):", s)
