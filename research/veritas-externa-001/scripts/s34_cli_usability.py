"""DUET-034 · facilidade de uso da CLI: ajuda dos comandos e mensagens de erro em enganos comuns.
Roda o CLI real (python -P -m ai_coordinator) num AI_COORDINATOR_HOME temporário. Mede: comandos com descrição,
argumentos com descrição, código de saída, se vaza traceback, tamanho da mensagem e se ela diz o que fazer.
Uso: s34_cli_usability.py <arvore> OUT.json"""
import json, os, re, subprocess, sys, tempfile
tree = sys.argv[1]; env = {**os.environ, "PYTHONPATH": tree + "/src", "AI_COORDINATOR_HOME": tempfile.mkdtemp()}
env.pop("AI_COORDINATOR_ROLE", None)
def cli(*a, stdin=None):
    r = subprocess.run([sys.executable, "-P", "-m", os.environ.get("S34_MODULE", "ai_coordinator"), *a], env=env, capture_output=True, text=True, timeout=60, input=stdin, cwd=tempfile.gettempdir())
    return r.returncode, r.stdout, r.stderr
_, top, _ = cli("--help")
subs = re.search(r"\{([a-z\-,]+)\}", top).group(1).split(",")
helped = set(re.findall(r"^    ([a-z\-]+)\s{2,}\S", top, re.M))
per = {}
for s in subs:
    code, out, err = cli(s, "--help")
    opts = re.findall(r"^  (--[a-z\-]+)(.*)$", out, re.M)
    with_desc = sum(1 for o, rest in opts if rest.strip() and not rest.strip().isupper())
    per[s] = {"has_summary": s in helped, "options": len(opts), "options_with_text": with_desc}
proj = tempfile.mkdtemp()
code, out, err = cli("new", "--project", proj, "--goal", "teste de uso")
task = json.loads(out)["id"] if code == 0 else None
bad = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False); bad.write("{nao e json"); bad.close()
unk = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False); json.dump({"resumo": "x"}, unk); unk.close()
ok = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False); json.dump({"summary": "x"}, ok); ok.close()
cases = {
 "resume_unknown_id": ("resume", "--task", "nao-existe"),
 "checkpoint_stale_revision": ("checkpoint", "--task", task, "--revision", "99", "--file", ok.name),
 "checkpoint_invalid_json": ("checkpoint", "--task", task, "--revision", "1", "--file", bad.name),
 "checkpoint_unknown_field": ("checkpoint", "--task", task, "--revision", "1", "--file", unk.name),
 "checkpoint_missing_file": ("checkpoint", "--task", task, "--revision", "1", "--file", "/nao/existe.json"),
 "bootstrap_missing_project": ("bootstrap", "--project", "/nao/existe/projeto"),
 "new_empty_goal": ("new", "--project", proj, "--goal", ""),
 "cancel_unknown_run": ("cancel", "--help"),
 "unknown_command": ("resum", "--task", "x"),
 "missing_required": ("checkpoint", "--task", task or "x"),
}
errs = {}
hint = re.compile(r"(use |run |try |execute|releia|rode|tente|use resume|--[a-z]|verifique|crie)", re.I)
for name, a in cases.items():
    if name == "cancel_unknown_run": continue
    code, out, err = cli(*a)
    msg = (err or out).strip()
    errs[name] = {"exit": code, "traceback": "Traceback (most recent call last)" in (err + out), "chars": len(msg),
                  "first_line": msg.splitlines()[-1][:160] if msg else "", "has_next_action": bool(hint.search(msg)),
                  "lang": "pt" if re.search(r"\b(n[aã]o|tarefa|revis[aã]o|campos|arquivo)\b", msg, re.I) else "en"}
res = {"tree": tree, "subcommands": len(subs), "with_summary": sum(v["has_summary"] for v in per.values()),
       "options": sum(v["options"] for v in per.values()), "options_with_text": sum(v["options_with_text"] for v in per.values()),
       "per_command": per, "errors": errs}
json.dump(res, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
print({k: res[k] for k in ("subcommands", "with_summary", "options", "options_with_text")})
for k, v in errs.items(): print(k, v)
