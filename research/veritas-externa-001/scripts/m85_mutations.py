"""Mutacoes de P-U85. Uso: python3 m85_mutations.py <arvore_com_P-U85> <arquivo_de_teste>"""
import shutil, subprocess, sys, tempfile
from pathlib import Path

tree, test = Path(sys.argv[1]), sys.argv[2]
U = "src/ai_coordinator/secret_scrub.py"
K = "src/ai_coordinator/knowledge.py"
T = "src/ai_coordinator/telemetry.py"
MUT = [
    ("M1 sem chave privada", U, '        text = _PEM.sub("[REDACTED_PRIVATE_KEY]", text)\n', '        pass\n'),
    ("M2 sem os prefixos novos (sk_live, GOCSPX, hf_)", U, '|sk_(?:live|test)_[A-Za-z0-9]{16,}', ''),
    ("M3 sem JWT", U, '        text = _JWT.sub(token, text)\n', '        pass\n'),
    ("M4 sem chave entre aspas", U, '        text = _QUOTED.sub(_quoted(token), text)\n', '        pass\n'),
    ("M5 memoria nao limpa o conteudo", K, '        content = _secret_scrub_u85.scrub_text(content)\n', ''),
    ("M6 memoria nao limpa o contexto", K, '_secret_scrub_u85.scrub_json_text(self._json_object(context, "context"))', 'self._json_object(context, "context")'),
    ("M7 ordem antiga (limpeza do modulo antes)", T, "    return _scrub_sensitive_text_antes_u85(_secret_scrub_u85.scrub_text(text, '[REDACTED_SECRET]'))", "    return _secret_scrub_u85.scrub_text(_scrub_sensitive_text_antes_u85(text), '[REDACTED_SECRET]')"),
    ("M8 sem cabecalho Cookie", U, '        text = _HEADER.sub(lambda m: m.group(1) + token, text)\n', '        pass\n'),
    ("M9 valor sem aspas sai mesmo sem digito", U, '        if "=" in sep or any(ch.isdigit() for ch in value):', '        if True:'),
    ("M10 chamada de codigo tambem sai", U, r';&]{4,}+)(?!\()")', r';&]{4,}+)")'),
]
ok = 0
for name, rel, old, new in MUT:
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "t"
        shutil.copytree(tree / "src", dst / "src")
        p = dst / rel
        s = p.read_text()
        if s.count(old) != 1:
            print(f"{name}: PADRAO NAO ENCONTRADO ({s.count(old)})"); continue
        p.write_text(s.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test],
                           env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(dst / "src")},
                           capture_output=True, text=True, cwd=d)
        caught = r.returncode != 0
        ok += caught
        last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        print(f"{name}: {'pega' if caught else 'ESCAPA'} ({last})")
print(f"total: {ok}/{len(MUT)} pegas")
