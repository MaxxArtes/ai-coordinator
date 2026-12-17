"""Mutação do P-M45 sobre /home/claude/mkf (main + P-M39 + P-M45), rodando tests/test_pm45_fts_find.py.
Mutantes marcados perf_only mudam só desempenho ou espaço (a pontuação em Python continua sendo o juiz final);
para eles 'survived' é o esperado e mostra que a restrição pelo índice não decide resultados sozinha."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/mkf"; D = "/home/claude/vx/research/veritas-externa-001"
K = "src/ai_coordinator/knowledge.py"
M = {
 "M1_ascii_guard_only": ("all(_FTS_SAFE_RE.fullmatch(t) for t in needle)", "all(t.isascii() for t in needle)", False),
 "M2_no_marker_in_query": ("for t in [*sorted(needle), _FTS_MARK])", "for t in sorted(needle))", False),
 "M3_no_marker_in_rows": ("\" THEN ' \" + _FTS_MARK + \"' ELSE '' END)\"", "\" THEN '' ELSE '' END)\"", False),
 "M4_no_backfill": ("        if not fts_existed:\n", "        if False:\n", False),
 "M5_no_update_trigger": ("AFTER UPDATE OF content, tags_json ON knowledge_entries BEGIN \"", "AFTER UPDATE OF revision ON knowledge_entries BEGIN \"", False),
 "M6_rows_without_tags": ("    \"({r}content || ' ' || coalesce((SELECT group_concat(value, ' ') FROM json_each({r}tags_json)), '')\"", "    \"({r}content || ' '\"", False),
 "M7_deferred_without_param": ("                params.insert(0, deferred_match)\n", "", False),
 "P1_always_restrict": ("            if hits < _FTS_RARE_CAP:\n", "            if True:\n", True),
 "P2_never_switch": ("if deferred_match is not None and scanned >= 2 * _FTS_RARE_CAP:", "if False:", True),
 "P3_no_delete_trigger": ("                DELETE FROM knowledge_fts WHERE rowid = old.rowid;\n            END\"\"\",", "                SELECT 1;\n            END\"\"\",", True),
 "P4_no_underscore_tokenchar": ("remove_diacritics 0 tokenchars '_'", "remove_diacritics 0", True),
 "P5_remove_diacritics": ("remove_diacritics 0 tokenchars '_'", "remove_diacritics 1 tokenchars '_'", True),
}
res = {}
for name, (a, b, perf) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC + "/src", dst + "/src")
    p = os.path.join(dst, K); s = open(p).read(); assert s.count(a) == 1, (name, s.count(a)); open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{D}/tests/test_pm45_fts_find.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = {"result": "killed" if r.returncode else "survived", "perf_only": perf, "tail": r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]}
    print(name, res[name], flush=True); shutil.rmtree(tmp)
json.dump(res, open(sys.argv[1], "w"), indent=1)
