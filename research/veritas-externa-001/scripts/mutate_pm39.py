"""Mutação do P-M39 sobre /home/claude/mki (main + P-M39), rodando tests/test_pm39_find_window.py."""
import json, os, shutil, subprocess, sys, tempfile
SRC = "/home/claude/mki"; D = "/home/claude/vx/research/veritas-externa-001"
M = {"M1_oldest_first_ties": ('results.sort(key=lambda r: (r["relevance_score"], r["created_at"], r["id"]), reverse=True)',
                              'results.sort(key=lambda r: (-r["relevance_score"], r["created_at"], r["id"]))'),
     "M2_single_page": ("            if len(rows) < page or at_best >= limit:\n", "            if True:\n"),
     "M3_prefilter_ignores_tags": ('                if needle and not any(token in text for token in needle):',
                                   '                if needle and not any(token in raw["content"].casefold() for token in needle):'),
     "M4_stop_on_any_match": ("            if len(rows) < page or at_best >= limit:\n", "            if len(rows) < page or len(results) >= limit:\n"),
     "M5_no_context_filter": ("                if any(k in saved_ctx and saved_ctx[k] != v for k, v in context.items()):\n                    continue\n", ""),
     "M6_no_casefold": ('text = (raw["content"] + " " + " ".join(json.loads(raw["tags_json"]))).casefold()',
                        'text = (raw["content"] + " " + " ".join(json.loads(raw["tags_json"])))'),
     "M7_no_index_perf_only": ('            "CREATE INDEX IF NOT EXISTS idx_knowledge_recent ON knowledge_entries(project_id, created_at, id)",\n', "")}
res = {}
for name, (a, b) in M.items():
    tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "t"); shutil.copytree(SRC + "/src", dst + "/src")
    p = dst + "/src/ai_coordinator/knowledge.py"; s = open(p).read(); assert s.count(a) == 1, (name, s.count(a)); open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-P", "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{D}/tests/test_pm39_find_window.py"],
                       env={**os.environ, "PYTHONPATH": dst + "/src"}, capture_output=True, text=True, timeout=100, cwd=tmp)
    res[name] = "killed" if r.returncode else "survived"; print(name, res[name], r.stdout.strip().splitlines()[-1]); shutil.rmtree(tmp)
json.dump(res, open(sys.argv[1], "w"), indent=1)
