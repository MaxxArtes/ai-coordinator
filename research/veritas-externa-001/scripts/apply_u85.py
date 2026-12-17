"""Aplica P-U85 numa arvore: python3 apply_u85.py <raiz_da_arvore> <caminho de secret_scrub_u85.py>."""
import shutil, sys, pathlib
root = pathlib.Path(sys.argv[1]) / "src" / "ai_coordinator"
shutil.copyfile(sys.argv[2], root / "secret_scrub.py")

WRAP = {
    "cli.py": ("scrub", "[REDACTED]"),
    "storage.py": ("scrub", "[REDACTED_SECRET]"),
    "telemetry.py": ("scrub_sensitive_text", "[REDACTED_SECRET]"),
    "resource_ledger.py": ("scrub_sensitive_text", "[REDACTED]"),
}
for fname, (func, token) in WRAP.items():
    p = root / fname
    s = p.read_text(encoding="utf-8")
    assert "P-U85" not in s, fname
    assert f"\ndef {func}(" in s, (fname, func)
    s = s.rstrip("\n") + f'''


# P-U85 (VERITAS EXTERNA 001): a lista unica de secret_scrub roda antes da limpeza propria deste modulo, para
# que um padrao antigo nao corte um valor entre aspas pela metade e deixe o resto para tras.
from . import secret_scrub as _secret_scrub_u85
_{func}_antes_u85 = {func}


def {func}(text):
    return _{func}_antes_u85(_secret_scrub_u85.scrub_text(text, {token!r}))
'''
    p.write_text(s, encoding="utf-8")

p = root / "knowledge.py"
s = p.read_text(encoding="utf-8")
assert "P-U85" not in s
a = '        self._validate_text(content, "content", self.MAX_CONTENT)\n'
assert s.count(a) == 1
s = s.replace(a, a + "        # P-U85: a memoria coletiva e lida por outros agentes; segredo colado no conteudo nao entra.\n"
                     "        content = _secret_scrub_u85.scrub_text(content)\n", 1)
for field in ("context", "evidence"):
    b = f'self._json_object({field}, "{field}")'
    assert s.count(b) >= 1, field
    s = s.replace(b + ", ", f"_secret_scrub_u85.scrub_json_text({b}), ", 1) if (b + ", ") in s else s.replace(b + ",", f"_secret_scrub_u85.scrub_json_text({b}),", 1)
s = s.rstrip("\n") + "\n\n\n# P-U85 (VERITAS EXTERNA 001)\nfrom . import secret_scrub as _secret_scrub_u85  # noqa: E402\n"
p.write_text(s, encoding="utf-8")
print("ok", root)
