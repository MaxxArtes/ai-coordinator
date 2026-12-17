"""Mutação de P-M25 contra tests/test_pm25_patch.py + tests/test_pm25_differential.py (SEEDS=30).
Uso: python3 mutate_pm25.py <arvore base> <arvore com P-M25>"""
import json, os, shutil, subprocess, sys, tempfile
base, tree = sys.argv[1], sys.argv[2]
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = os.path.join(tree, "src/ai_coordinator/knowledge.py"); orig = open(src).read()
MUT = {
 "M1_no_permission_clause": ("        clauses = [clause]\n        sub = ", "        clauses = ['1']; params = []\n        sub = "),
 "M2_no_project_filter": ("        if project_id is not None:\n            clauses.append(\"project_id = ?\")\n            params.append(project_id)\n        if kinds:\n            clauses.append(\"kind IN (\" + \",\".join(\"?\" for _ in kinds) + \")\")\n            params.extend(kinds)\n        rows = self.db.execute(\"SELECT * FROM knowledge_entries WHERE \" + \" AND \".join(clauses)\n                               + \" ORDER BY created_at DESC, id DESC\"",
                          "        if kinds:\n            clauses.append(\"kind IN (\" + \",\".join(\"?\" for _ in kinds) + \")\")\n            params.extend(kinds)\n        rows = self.db.execute(\"SELECT * FROM knowledge_entries WHERE \" + \" AND \".join(clauses)\n                               + \" ORDER BY created_at DESC, id DESC\""),
 "M3_oldest_first": ("+ \" ORDER BY created_at DESC, id DESC\"", "+ \" ORDER BY created_at ASC, id ASC\""),
 "M4_ignore_fact_kind": ("            sub += \" AND fact_kind = ?\"\n            sub_params.append(fact_kind)", "            pass"),
 "M5_old_window_back": ("+ \" ORDER BY created_at DESC, id DESC\", params)", "+ \" ORDER BY created_at DESC, id DESC LIMIT 100\", params)"),
 "M6_drop_context_filter": ("            if any(k in saved_ctx and saved_ctx[k] != v for k, v in context.items()):\n                continue\n            hay = set", "            hay = set"),
}
res = {}
for name, (a, b) in MUT.items():
    assert orig.count(a) == 1, name
    tmp = tempfile.mkdtemp(); shutil.copytree(os.path.join(tree, "src"), os.path.join(tmp, "src"))
    open(os.path.join(tmp, "src/ai_coordinator/knowledge.py"), "w").write(orig.replace(a, b))
    env = {**os.environ, "PYTHONPATH": os.path.join(tmp, "src"), "BASE_TREE": base, "PATCH_TREE": tmp, "SEEDS": "30"}
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        os.path.join(here, "tests/test_pm25_patch.py"), os.path.join(here, "tests/test_pm25_differential.py")],
                       cwd="/tmp", env=env, capture_output=True, text=True, timeout=1200)
    tail = [l for l in r.stdout.splitlines() if l.strip()][-1:]
    res[name] = ("killed" if r.returncode else "survived") + " | " + (tail[0] if tail else "")
    shutil.rmtree(tmp)
print(json.dumps(res, indent=1))
