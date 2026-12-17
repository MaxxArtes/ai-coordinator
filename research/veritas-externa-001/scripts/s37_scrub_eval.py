"""DUET-037 · P-S37: compara variantes do scrub do armazenamento.
Recall: 24 segredos falsos em formatos comuns (dentro de json.dumps, como o snapshot é gravado); JSON precisa continuar válido.
Falso positivo: linhas benignas (docs .md do repositório e código .py de src/, sem os testes com segredos falsos, em /tmp/m0) que a limpeza altera.
Uso: python3 s37_scrub_eval.py OUT.json  (PYTHONPATH com a árvore cujo storage.scrub se quer medir, ou --variants)"""
import json, pathlib, re, sys
F = "FAKEFAKE"
SECRETS = ["sk-proj-" + "a1" * 12, "ghp_" + "b2" * 18, "gho_" + "c3" * 18, "AIza" + "d4" * 18, "glpat-" + "e5" * 10,
  "AKIA" + "ABCDEFGH12345678", "password=Hunter2" + F, "PASSWORD: " + "s3cr3t" + F, "senha=Abc12345", "api_key=k9" + F,
  "API-KEY: zz" + F + "99", "token=tok" + F + "1", "secret=" + F + "77", 'password="quoted1' + F + '"', "api_key='q2" + F + "'",
  "Authorization: Bearer abcDEF123456ghiJKL", "postgres://admin:P4ss" + F + "@db.local/app", "https://user:tok" + F + "9@git.example/x",
  "export TOKEN=t0k" + F, "DB_PASSWORD=pw" + F + "1", "aws_secret_access_key=" + "Ab1" * 13 + "C", "pwd=Lw9" + F,
  "correct horse password=correcthorsebattery", "token: ey" + F + "J9.x"]
def stored(scrub, s):
    out = scrub(json.dumps({"summary": f"usei {s} no deploy"}, ensure_ascii=False))
    try: v = json.loads(out)["summary"]
    except Exception: return None
    return v
def corpus():
    root = pathlib.Path("/tmp/m0"); L = []
    for pat in ("*.md", "*.py"):
        L += [(pat, l) for f in (root if pat == "*.md" else root / "src").rglob(pat) for l in f.read_text(errors="ignore").splitlines() if l.strip()]
    return L
def evaluate(name, scrub):
    rec = {}; leaked = []; broken = 0
    for s in SECRETS:
        v = stored(scrub, s)
        if v is None: broken += 1; continue
        core = re.sub(r"^.*?[=:]\s*['\"]?", "", s) if re.search(r"[=:]\s", s) or "=" in s else s
        core = s.split("@")[0].split(":")[-1] if "://" in s else core
        core = core.strip("'\"")[-10:]
        if core in v: leaked.append(s[:24])
    fp = {"md": 0, "py": 0}; tot = {"md": 0, "py": 0}; ex = []
    for pat, l in corpus():
        k = pat[2:]; tot[k] += 1
        if scrub(l) != l:
            fp[k] += 1
            if len(ex) < 6: ex.append(l.strip()[:90])
    return {"variant": name, "secrets": len(SECRETS), "leaked": len(leaked), "leaked_list": leaked, "json_broken": broken,
            "fp_md": fp["md"], "lines_md": tot["md"], "fp_py": fp["py"], "lines_py": tot["py"], "fp_examples": ex}
if __name__ == "__main__":
    import importlib
    res = []
    for spec in sys.argv[2:]:
        name, tree = spec.split("=", 1)
        for m in [k for k in sys.modules if k.startswith("ai_coordinator")]: del sys.modules[m]
        sys.path.insert(0, tree + "/src"); st = importlib.import_module("ai_coordinator.storage"); sys.path.pop(0)
        r = evaluate(name, st.scrub); res.append(r)
        print(name, {k: r[k] for k in ("leaked", "json_broken", "fp_md", "fp_py", "lines_py")}, r["leaked_list"])
    json.dump(res, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
