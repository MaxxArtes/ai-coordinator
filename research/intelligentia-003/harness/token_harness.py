"""INTELLIGENTIA 003 - bateria limitada de medição REAL de tokens com a assinatura do Claude Code.

Nada aqui chama API paga. O harness roda o `claude` local (`claude -p`, saída stream-json) e lê o uso que a
própria CLI informa (input, cache_creation, cache_read, output, requisições, tempo). Sem `--execute` nada é
enviado ao modelo.

Braços (mesmo modelo, mesmo esforço, mesmo isolamento: --setting-sources project, --strict-mcp-config):
  native    Claude Code puro, ferramentas Read/Grep/Glob, só a pergunta.
  coord     Coordinator atual: prefixo do Coordinator + MAPA COMPLETO de símbolos sempre carregado
            (+ ponte MCP do Coordinator se --bridge-mcp-config for dado). Read/Grep/Glob.
  selective Recuperação seletiva: fatia do mapa só com os nomes da tarefa + faixas de linhas pré-lidas e
            mescladas; Read só para o que faltar.
  fast      Caminho rápido: memória verificada (vínculo pelo sha do arquivo) responde sem modelo quando
            todos os fatos estão vinculados ao sha atual; senão ONE_SHOT sem ferramentas (<=2 fatos no mapa)
            ou o mesmo caminho do selective. A memória só guarda respostas do próprio braço, nunca o oráculo.

Qualidade: cada pergunta tem resposta conferida pelo AST do snapshot (oráculo da INTELLIGENTIA 001).
Todo o contexto que a CLI envia (prompt de sistema, ferramentas, mapa, prefixos, memória) entra no uso
medido; `components` isola o custo fixo de cada parte por diferença entre chamadas mínimas.

Uso:
  python token_harness.py plan       --src <src> [--seed 3]                 # sem modelo
  python token_harness.py components --src <src> --out <dir> --execute ...  # ~5 chamadas
  python token_harness.py run        --src <src> --out <dir> --execute ...  # bateria
  python token_harness.py report     --out <dir>
  python token_harness.py selftest                                          # CLI falsa, sem cota
"""
from __future__ import annotations

import argparse
import ast
import datetime as _dt
import hashlib
import json
import os
import random
import re
import shutil
import statistics as st
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent.parent
sys.path.insert(0, str(RESEARCH / "intelligentia-001" / "prototypes"))
from corpus import Corpus  # noqa: E402

ARMS = ("native", "coord", "selective", "fast")
SIZES = {"S": 1, "M": 3, "L": 6}
PAID_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
            "CLAUDE_CODE_USE_FOUNDRY", "ANTHROPIC_BASE_URL", "AWS_BEARER_TOKEN_BEDROCK")
QUOTA_PATTERN = re.compile(r"usage limit|limit reached|rate.?limit|hit your limit|quota|\b429\b|overloaded", re.I)
BUSY_PATTERNS = ("veritas", "benchmark_runner", "quick_benchmark", "pytest", "e7_scheduler", "e10_size_sources",
                 "token_harness")
DEFAULT_VERITAS_LOCKS = ("~/.ai-coordinator/locks/veritas-002.lock", "~/.ai-coordinator/locks/veritas.lock")
OWN_LOCK = "~/.ai-coordinator/locks/intelligentia-003-tokens.lock"
DENY = ["Bash", "PowerShell", "Edit", "Write", "MultiEdit", "NotebookEdit", "WebFetch", "WebSearch", "Task", "Agent"]
COORD_PREFIX = ("Você opera sob o AI Coordinator. Responda só com evidência do workspace. "
                "Use o mapa de símbolos abaixo para ir direto às linhas certas.\n")
ANSWER_RULE = ('Ao final, escreva UMA linha só com JSON: {"answers": {"<id>": "<valor>"}} '
               "usando exatamente os ids das perguntas.")


# ----------------------------------------------------------------------------- bateria
def _unique_classes(c):
    names = {}
    for f in c.facts:
        if f.kind == "class_file":
            names.setdefault(f.key, []).append(f)
    return [v[0] for v in names.values() if len(v) == 1 and len(c.defs.get(v[0].key, [])) == 1]


def question(f):
    if f.kind == "sig":
        rel, rest = f.key.split("::")
        name, line = rest.split("@")
        return f"Parâmetros, em ordem e separados por vírgula (inclua self/cls), da função `{name}` em `{rel}` linha {line}."
    if f.kind == "const":
        rel, name = f.key.split("::")
        return f"Valor (repr Python) da constante de módulo `{name}` em `{rel}`."
    if f.kind == "class_file":
        return f"Caminho, relativo à raiz do workspace, do arquivo que define a classe `{f.key}`."
    raise ValueError(f.kind)


def names_of(f):
    if f.kind == "sig":
        return [f.key.split("::")[1].split("@")[0]]
    if f.kind == "const":
        return [f.key.split("::")[1]]
    return [f.key]


def ranges_of(c, f):
    if f.kind == "class_file":
        r, a, _ = c.defs[f.key][0]
        return [(r, a, a)]
    return [(f.file, min(f.lines), max(f.lines))]


def build_battery(c, seed, n_s=4, n_m=2, n_l=2, repeat_share=0.34, mutate_every=3):
    """Tarefas com fatos sig/const/class_file; parte dos fatos se repete (memória pode ajudar) e, a cada
    `mutate_every` tarefas, um arquivo já visto muda de sha (apêndice de comentário, valores intactos)."""
    rng = random.Random(seed)
    pool = [f for f in c.facts if f.kind in ("sig", "const")] + _unique_classes(c)
    pool = [f for f in pool if f.kind != "sig" or len(f.lines) <= 6]
    rng.shuffle(pool)
    seen, tasks, cursor = [], [], 0
    plan = ["S"] * n_s + ["M"] * n_m + ["L"] * n_l
    rng.shuffle(plan)
    for i, size in enumerate(plan):
        k = SIZES[size]
        facts = []
        while len(facts) < k:
            if seen and rng.random() < repeat_share:
                f = rng.choice(seen)
            else:
                f, cursor = pool[cursor], cursor + 1
            if f not in facts:
                facts.append(f)
        mutation = None
        if i and i % mutate_every == 0 and seen:
            mutation = rng.choice(sorted({x.file for x in seen}))
        tasks.append({"id": f"t{i:02d}_{size}", "size": size, "facts": [f.fid for f in facts], "mutation": mutation})
        seen.extend(x for x in facts if x not in seen)
    # Duas tarefas de controle no fim, sempre presentes: repetição com fonte intacta (o caminho rápido pode
    # responder sem modelo) e repetição logo após a fonte mudar (a memória tem de ser descartada).
    muts = {t["mutation"] for t in tasks if t["mutation"]}
    intact = [f for f in seen if f.file not in muts]
    stale = [f for f in seen if f.file not in muts and f is not (intact[0] if intact else None)]
    n = len(tasks)
    if intact:
        tasks.append({"id": f"t{n:02d}_S_repete", "size": "S", "facts": [intact[0].fid], "mutation": None})
    if stale:
        f = stale[-1]
        tasks.append({"id": f"t{n + 1:02d}_S_fonte_mudou", "size": "S", "facts": [f.fid], "mutation": f.file})
    return tasks


# ----------------------------------------------------------------------------- workspace
def tree_sha(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.py")):
        h.update(str(p.relative_to(root)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def make_workspace(src: Path, dest: Path, mutations: list[str]):
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for n, rel in enumerate(mutations, 1):
        with (dest / rel).open("a", encoding="utf-8") as fh:
            fh.write(f"\n# intelligentia-003 mutacao {n}\n")
    (dest / ".claude").mkdir(exist_ok=True)
    return dest


def file_sha(ws: Path, rel: str) -> str:
    return hashlib.sha256((ws / rel).read_bytes()).hexdigest()


# ----------------------------------------------------------------------------- qualidade
def _norm(kind, v):
    v = str(v).strip().strip("`")
    if kind == "sig":
        return [p.strip() for p in v.strip("()[]").split(",") if p.strip()]
    if kind == "const":
        try:
            return ast.literal_eval(v)
        except Exception:
            return v.strip("'\"")
    return v.replace("\\", "/").removeprefix("./").removeprefix("src/")


def parse_answers(text: str) -> dict:
    for line in reversed((text or "").strip().splitlines()):
        line = line.strip().strip("`")
        if line.startswith("{") and "answers" in line:
            try:
                return {str(k): v for k, v in json.loads(line)["answers"].items()}
            except Exception:
                continue
    m = re.search(r'\{\s*"answers"\s*:\s*\{.*?\}\s*\}', text or "", re.S)
    if m:
        try:
            return {str(k): v for k, v in json.loads(m.group(0))["answers"].items()}
        except Exception:
            pass
    return {}


def grade(c, facts, answers):
    ok = sum(1 for f in facts if f"f{f.fid}" in answers
             and _norm(f.kind, answers[f"f{f.fid}"]) == _norm(f.kind, c.value(f)))
    return {"correct": ok, "total": len(facts), "accuracy": round(ok / len(facts), 4)}


# ----------------------------------------------------------------------------- prompts por braço
def full_map(c):
    return "".join(f"{n} {r}:{a}-{z}\n" for n, locs in sorted(c.defs.items()) for r, a, z in locs)


def selective_map(c, facts):
    names = sorted({n for f in facts for n in names_of(f)})
    return "".join(f"{n} {r}:{a}-{z}\n" for n in names for r, a, z in c.defs.get(n, []))


def prefetch(ws: Path, c, facts, pad=2):
    from token_router_compat import merge_ranges
    rngs = merge_ranges([(r, max(1, a - pad), z + pad) for f in facts for r, a, z in ranges_of(c, f)])
    out = []
    for r, a, z in rngs:
        lines = (ws / r).read_text(encoding="utf-8").splitlines()
        z = min(z, len(lines))
        out.append(f"### {r}:{a}-{z}\n" + "\n".join(f"{i}:{lines[i - 1]}" for i in range(a, z + 1)))
    return "\n".join(out)


def task_prompt(facts):
    qs = "\n".join(f"- id f{f.fid}: {question(f)}" for f in facts)
    return f"Responda às perguntas sobre o código deste workspace (somente leitura).\n{qs}\n{ANSWER_RULE}\n"


# ----------------------------------------------------------------------------- execução da CLI
def child_env():
    env = {k: v for k, v in os.environ.items() if k not in PAID_ENV and not k.startswith(("AI_COORDINATOR",))}
    env["DISABLE_AUTOUPDATER"] = "1"
    return env


def claude_cmd(exe, model, effort, *, tools, max_turns, append=None, mcp_config=None):
    cmd = [exe, "-p", "--setting-sources", "project", "--strict-mcp-config",
           "--mcp-config", mcp_config or '{"mcpServers":{}}', "--model", model, "--output-format", "stream-json",
           "--verbose", "--no-session-persistence", "--permission-mode", "default", "--max-turns", str(max_turns),
           "--tools", ",".join(tools) if tools else "", "--disallowedTools", *DENY]
    if tools:
        cmd += ["--allowedTools", *tools]
    if effort:
        cmd += ["--effort", effort]
    if append:
        # arquivo, e não argumento: o mapa completo (~65 KB) passa do limite de linha de comando do Windows
        path = Path(tempfile.gettempdir()) / f"i003_append_{hashlib.sha256(append.encode()).hexdigest()[:16]}.txt"
        path.write_text(append, encoding="utf-8")
        cmd += ["--append-system-prompt-file", str(path)]
    return cmd


def run_cli(cmd, prompt, ws: Path, run_dir: Path, timeout: int) -> dict:
    run_dir.mkdir(parents=True, exist_ok=True)
    events, start = [], time.monotonic()
    kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    with (run_dir / "stderr.log").open("wb") as err, (run_dir / "stream.jsonl").open("w", encoding="utf-8") as out:
        proc = subprocess.Popen(cmd, cwd=ws, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                                env=child_env(), **kwargs)

        def reader():
            for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    ev = {"type": "raw", "text": line[:2000]}
                t = round(time.monotonic() - start, 3)
                events.append((t, ev))
                out.write(json.dumps({"t": t, "e": ev}, ensure_ascii=False) + "\n")

        th = threading.Thread(target=reader, daemon=True)
        th.start()
        proc.stdin.write(prompt.encode("utf-8"))
        proc.stdin.close()
        timed_out = False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            proc.wait(timeout=30)
        th.join(timeout=30)
    stderr = (run_dir / "stderr.log").read_text(encoding="utf-8", errors="replace")
    return {"events": events, "timed_out": timed_out, "exit": proc.returncode,
            "wall_s": round(time.monotonic() - start, 3), "stderr_tail": stderr[-2000:]}


def usage_of(events) -> dict:
    init = result = None
    by_msg, tools, limits = {}, 0, []
    for _, e in events:
        k = e.get("type")
        if k == "system" and e.get("subtype") == "init":
            init = e
        elif k == "assistant":
            m = e.get("message") or {}
            if m.get("id") and m.get("usage"):
                by_msg[m["id"]] = m["usage"]
            tools += sum(1 for b in m.get("content") or [] if isinstance(b, dict) and b.get("type") == "tool_use")
        elif k == "result":
            result = e
        elif "rate_limit" in str(k):
            limits.append(e)
    tot = dict.fromkeys(("input", "cache_creation", "cache_read", "output"), 0)
    src = "indisponivel"
    mu = (result or {}).get("modelUsage")
    if mu:
        src = "real"
        for u in mu.values():
            tot["input"] += u.get("inputTokens", 0) or 0
            tot["cache_creation"] += u.get("cacheCreationInputTokens", 0) or 0
            tot["cache_read"] += u.get("cacheReadInputTokens", 0) or 0
            tot["output"] += u.get("outputTokens", 0) or 0
    elif by_msg:
        src = "real-parcial"
        for u in by_msg.values():
            tot["input"] += u.get("input_tokens", 0) or 0
            tot["cache_creation"] += u.get("cache_creation_input_tokens", 0) or 0
            tot["cache_read"] += u.get("cache_read_input_tokens", 0) or 0
            tot["output"] += u.get("output_tokens", 0) or 0
    return {**tot, "total": sum(tot.values()), "uncached": tot["input"] + tot["cache_creation"] + tot["output"],
            "requests": len(by_msg), "tool_calls": tools, "num_turns": (result or {}).get("num_turns"),
            "duration_api_ms": (result or {}).get("duration_api_ms"), "is_error": bool((result or {}).get("is_error")),
            "api_key_source": (init or {}).get("apiKeySource"), "model": (init or {}).get("model"),
            "result_text": (result or {}).get("result") or "", "rate_limit_events": limits, "usage_source": src}


# ----------------------------------------------------------------------------- travas de cota
def _process_lines():
    try:
        if os.name == "nt":
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }"],
                                 capture_output=True, text=True, timeout=30).stdout
        else:
            out = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True, timeout=30).stdout
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)
    me = str(os.getpid())
    return [ln for ln in out.splitlines() if ln.strip() and not ln.strip().startswith(me + " ")], None


def preflight(args) -> list[str]:
    problems = []
    for k in PAID_ENV:
        if os.environ.get(k):
            problems.append(f"variável {k} definida: o braço poderia usar API paga. Remova-a deste terminal.")
    if not args.confirm_veritas_idle:
        problems.append("falta --confirm-veritas-idle: confirme que a VERITAS 002 terminou ou está pausada e "
                        "não precisa da cota agora.")
    for p in list(DEFAULT_VERITAS_LOCKS) + ([args.veritas_lock] if args.veritas_lock else []) + \
            ([os.environ["VERITAS_LOCK"]] if os.environ.get("VERITAS_LOCK") else []):
        if Path(os.path.expanduser(p)).exists():
            problems.append(f"trava da VERITAS presente: {p}")
    lines, err = _process_lines()
    if lines is None:
        problems.append(f"não consegui listar processos ({err}); sem isso não sei se há benchmark rodando")
    else:
        ignore = set(args.ignore_process or [])
        for ln in lines:
            low = ln.lower()
            hit = [p for p in BUSY_PATTERNS if p in low and p not in ignore and "token_harness" not in low]
            if hit or (" -p" in low and "claude" in low and "token_harness" not in low):
                problems.append(f"processo concorrente ({','.join(hit) or 'claude -p'}): {ln.strip()[:160]}")
    return problems


class Guard:
    def __init__(self, args):
        self.max_runs, self.done, self.args = args.max_runs, 0, args
        self.lock = Path(os.path.expanduser(OWN_LOCK))

    def __enter__(self):
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        if self.lock.exists():
            raise SystemExit(f"outra bateria INTELLIGENTIA 003 está ativa ({self.lock}); remova se for resto antigo")
        self.lock.write_text(json.dumps({"pid": os.getpid(), "since": _dt.datetime.now().isoformat()}))
        return self

    def __exit__(self, *exc):
        self.lock.unlink(missing_ok=True)

    def before(self):
        if self.done >= self.max_runs:
            raise StopIteration(f"limite de {self.max_runs} chamadas atingido")
        for p in list(DEFAULT_VERITAS_LOCKS) + ([self.args.veritas_lock] if self.args.veritas_lock else []):
            if Path(os.path.expanduser(p)).exists():
                raise StopIteration(f"a VERITAS criou {p}: parei para liberar a cota")

    def after(self, u, run):
        self.done += 1
        if self.args.selftest:
            return
        if u["api_key_source"] not in ("none",):
            raise StopIteration(f"apiKeySource={u['api_key_source']!r}: não é a assinatura; parei sem continuar")
        blob = (run["stderr_tail"] or "") + " " + (u["result_text"] if u["is_error"] else "")
        if QUOTA_PATTERN.search(blob):
            raise StopIteration("sinal de limite de uso/cota: parei para não disputar com a VERITAS")
        for ev in u["rate_limit_events"]:
            info = json.dumps(ev).lower()
            if any(w in info for w in ("rejected", "exceeded", "allowed_warning")):
                raise StopIteration("evento de limite de uso da CLI: parei")


# ----------------------------------------------------------------------------- braços
class FastMemory:
    """Memória do braço fast: valor + sha do arquivo de origem no momento da resposta do modelo."""

    def __init__(self):
        self.d = {}

    def get(self, ws, f):
        rec = self.d.get(f.key)
        return rec["value"] if rec and rec["sha"] == file_sha(ws, f.file) else None

    def put(self, ws, f, value):
        self.d[f.key] = {"value": value, "sha": file_sha(ws, f.file)}


def run_arm(arm, c, facts, ws, run_dir, args, mem: FastMemory | None, exe):
    t0 = time.perf_counter()
    route, prompt, kw = arm, task_prompt(facts), {}
    answers_local = {}
    if arm == "native":
        kw = dict(tools=["Read", "Grep", "Glob"], max_turns=args.max_turns)
    elif arm == "coord":
        kw = dict(tools=["Read", "Grep", "Glob"], max_turns=args.max_turns,
                  append=COORD_PREFIX + "## Mapa de símbolos (nome arquivo:linha-início-fim)\n" + full_map(c),
                  mcp_config=args.bridge_mcp_config)
    else:
        todo = facts
        if arm == "fast":
            for f in facts:
                v = mem.get(ws, f)
                if v is not None:
                    answers_local[f"f{f.fid}"] = v
            todo = [f for f in facts if f"f{f.fid}" not in answers_local]
            if not todo:
                route = "DETERMINISTIC"
                ans = dict(answers_local)
                return {"route": route, "answers": ans, "usage": {
                    "input": 0, "cache_creation": 0, "cache_read": 0, "output": 0, "total": 0, "uncached": 0,
                    "requests": 0, "tool_calls": 0, "usage_source": "sem-modelo", "api_key_source": None,
                    "is_error": False}, "wall_s": round(time.perf_counter() - t0, 4)}
            route = "ONE_SHOT" if len(todo) <= 2 else "BATCHED"
        ctx = ("## Mapa seletivo\n" + selective_map(c, todo) + "\n## Trechos pré-lidos\n" + prefetch(ws, c, todo))
        prompt = task_prompt(todo) + "\n" + ctx + "\nSe algum trecho não bastar, leia só as linhas que faltam.\n"
        if route == "ONE_SHOT":
            kw = dict(tools=[], max_turns=1)
        else:
            kw = dict(tools=["Read"], max_turns=args.max_turns)
    cmd = claude_cmd(exe, args.model, args.effort, **kw)
    (run_dir).mkdir(parents=True, exist_ok=True)
    (run_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
    (run_dir / "cmd.json").write_text(json.dumps(cmd[:1] + ["..."] + cmd[1:], ensure_ascii=False), encoding="utf-8")
    run = run_cli(cmd, prompt, ws, run_dir, args.timeout)
    u = usage_of(run["events"])
    answers = parse_answers(u["result_text"])
    if arm == "fast" and route == "ONE_SHOT" and len(answers) < len(todo) and not args.no_retry:
        # recuperação incremental: só os fatos sem resposta, com Read liberado
        miss = [f for f in todo if f"f{f.fid}" not in answers]
        p2 = task_prompt(miss) + "\n## Mapa seletivo\n" + selective_map(c, miss)
        run2 = run_cli(claude_cmd(exe, args.model, args.effort, tools=["Read"], max_turns=args.max_turns),
                       p2, ws, run_dir / "retry", args.timeout)
        u2 = usage_of(run2["events"])
        for k in ("input", "cache_creation", "cache_read", "output", "total", "uncached", "requests", "tool_calls"):
            u[k] += u2[k]
        answers.update(parse_answers(u2["result_text"]))
        run["wall_s"] += run2["wall_s"]
        route += "+RETRY"
    if arm == "fast":
        for f in todo:
            if f"f{f.fid}" in answers:
                mem.put(ws, f, answers[f"f{f.fid}"])
        answers.update(answers_local)
    return {"route": route, "answers": answers, "usage": u, "wall_s": run["wall_s"], "run": run}


# ----------------------------------------------------------------------------- subcomandos
def load_corpus(src):
    return Corpus(str(src))


def cmd_plan(args):
    c = load_corpus(args.src)
    tasks = build_battery(c, args.seed)
    calls = sum(1 for _ in tasks) * (len(ARMS)) * args.reps
    print(json.dumps({"src_tree_sha": tree_sha(Path(args.src)), "tasks": tasks,
                      "full_map_bytes": len(full_map(c).encode()),
                      "max_cli_calls_upper_bound": calls + len(tasks) * args.reps,
                      "note": "upper bound inclui 1 retry por tarefa no braço fast; DETERMINISTIC custa 0"},
                     indent=1, ensure_ascii=False))
    return 0


def _exe(args):
    exe = args.claude_exe or shutil.which("claude")
    if not exe:
        raise SystemExit("CLI `claude` não encontrada no PATH")
    return exe


def _preflight_or_die(args):
    if not args.execute:
        raise SystemExit("modo de ensaio: nada foi enviado ao modelo. Use `plan` para ver a bateria e "
                         "--execute para rodar.")
    if args.selftest:
        return
    probs = preflight(args)
    if probs:
        print("Não vou rodar:\n- " + "\n- ".join(probs), file=sys.stderr)
        raise SystemExit(2)


def cmd_components(args):
    """Custo fixo real de cada componente por diferença: chamadas mínimas de 1 turno sem ferramentas."""
    _preflight_or_die(args)
    c, exe, out = load_corpus(args.src), _exe(args), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tasks = build_battery(c, args.seed)
    some = [x for x in c.facts if x.fid in tasks[0]["facts"]]
    mem_block = "## Memória verificada\n" + "".join(f"{x.key} = {c.value(x)!r} sha={c.sha(x.file)[:12]}\n"
                                                    for x in c.facts[:40])
    variants = {
        "base_sem_ferramentas": dict(tools=[], append=None),
        "ferramentas_leitura": dict(tools=["Read", "Grep", "Glob"], append=None),
        "prefixo_coordinator": dict(tools=[], append=COORD_PREFIX),
        "mapa_completo": dict(tools=[], append=COORD_PREFIX + full_map(c)),
        "mapa_seletivo_tarefa0": dict(tools=[], append=COORD_PREFIX + selective_map(c, some)),
        "memoria_40_fatos": dict(tools=[], append=mem_block),
    }
    if args.bridge_mcp_config:
        variants["ponte_mcp"] = dict(tools=[], append=None, mcp_config=args.bridge_mcp_config)
    rows = []
    with Guard(args) as g, tempfile.TemporaryDirectory() as td:
        ws = make_workspace(Path(args.src), Path(td) / "ws", [])
        for name, v in variants.items():
            try:
                g.before()
            except StopIteration as stop:
                print(f"parada: {stop}")
                break
            run = run_cli(claude_cmd(exe, args.model, args.effort, max_turns=1, **v), "Responda somente: OK",
                          ws, out / "components" / name, args.timeout)
            u = usage_of(run["events"])
            rows.append({"variant": name, "bytes_appended": len((v.get("append") or "").encode()),
                         **{k: u[k] for k in ("input", "cache_creation", "cache_read", "output", "total",
                                              "requests", "api_key_source", "usage_source")}})
            try:
                g.after(u, run)
            except StopIteration as stop:
                print(f"parada: {stop}")
                break
    base = next((r for r in rows if r["variant"] == "base_sem_ferramentas"), None)
    for r in rows:
        ctx = r["input"] + r["cache_creation"] + r["cache_read"]
        r["context_tokens"] = ctx
        if base:
            r["delta_vs_base"] = ctx - (base["input"] + base["cache_creation"] + base["cache_read"])
    (out / "components.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rows, indent=1, ensure_ascii=False))
    return 0


def cmd_run(args):
    _preflight_or_die(args)
    c, exe, out = load_corpus(args.src), _exe(args), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tasks = build_battery(c, args.seed)
    byid = {f.fid: f for f in c.facts}
    arms = args.arms or list(ARMS)
    meta = {"started": _dt.datetime.now().isoformat(), "src_tree_sha": tree_sha(Path(args.src)), "model": args.model,
            "effort": args.effort, "arms": arms, "reps": args.reps, "seed": args.seed, "tasks": tasks,
            "selftest": bool(args.selftest), "claude_version": subprocess.run([exe, "--version"], capture_output=True, stdin=subprocess.DEVNULL,
                                                                              text=True, timeout=60).stdout.strip()}
    (out / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    results = (out / "results.jsonl").open("a", encoding="utf-8")
    rng = random.Random(args.seed + 7)
    with Guard(args) as g:
        for rep in range(args.reps):
            mems = {a: FastMemory() for a in arms}
            muts = []
            for t in tasks:
                if t["mutation"]:
                    muts.append(t["mutation"])
                facts = [byid[i] for i in t["facts"]]
                order = list(arms)
                rng.shuffle(order)
                for arm in order:
                    try:
                        g.before()
                    except StopIteration as stop:
                        print(f"parada: {stop}")
                        return 3
                    with tempfile.TemporaryDirectory() as td:
                        ws = make_workspace(Path(args.src), Path(td) / "ws", muts)
                        rd = out / "runs" / f"r{rep}" / t["id"] / arm
                        res = run_arm(arm, c, facts, ws, rd, args, mems[arm], exe)
                    q = grade(c, facts, res["answers"])
                    u = res["usage"]
                    row = {"rep": rep, "task": t["id"], "size": t["size"], "arm": arm, "route": res["route"],
                           "wall_s": res["wall_s"], **q,
                           **{k: u.get(k) for k in ("input", "cache_creation", "cache_read", "output", "total",
                                                    "uncached", "requests", "tool_calls", "duration_api_ms",
                                                    "is_error", "api_key_source", "usage_source", "model")}}
                    results.write(json.dumps(row, ensure_ascii=False) + "\n")
                    results.flush()
                    print(f"{t['id']} {arm:9s} {res['route']:14s} tokens={u.get('total')} req={u.get('requests')} "
                          f"acc={q['accuracy']}")
                    if res["route"] != "DETERMINISTIC":
                        try:
                            g.after(u, res["run"])
                        except StopIteration as stop:
                            print(f"parada: {stop}")
                            return 3
                    time.sleep(args.sleep)
    return 0


def _boot_ci(xs, seed=11, n=2000):
    if len(xs) < 2:
        return None
    r = random.Random(seed)
    meds = sorted(st.median(r.choice(xs) for _ in xs) for _ in range(n))
    return [round(meds[int(0.025 * n)], 4), round(meds[int(0.975 * n)], 4)]


def cmd_report(args):
    out = Path(args.out)
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    by = {}
    for r in rows:
        by.setdefault((r["rep"], r["task"]), {})[r["arm"]] = r
    rep = {"meta": {k: meta[k] for k in ("model", "effort", "reps", "seed", "src_tree_sha", "selftest",
                                         "claude_version")}, "n_rows": len(rows), "arms": {}}
    sources = sorted({r["usage_source"] for r in rows})
    rep["usage_sources"] = sources
    rep["is_real"] = (not meta["selftest"]) and all(s in ("real", "real-parcial", "sem-modelo") for s in sources) \
        and all(r["api_key_source"] in (None, "none") for r in rows)
    for arm in meta["arms"]:
        mine = [r for r in rows if r["arm"] == arm]
        if not mine:
            continue
        entry = {}
        for size in ("S", "M", "L", "all"):
            sel = [r for r in mine if size == "all" or r["size"] == size]
            if not sel:
                continue
            ratios = []
            for r in sel:
                nat = by[(r["rep"], r["task"])].get("native")
                if nat and nat["total"]:
                    ratios.append(r["total"] / nat["total"] - 1)
            entry[size] = {
                "n": len(sel),
                "median_total": st.median(r["total"] for r in sel),
                "median_uncached": st.median(r["uncached"] for r in sel),
                "median_input": st.median(r["input"] for r in sel),
                "median_cache_creation": st.median(r["cache_creation"] for r in sel),
                "median_cache_read": st.median(r["cache_read"] for r in sel),
                "median_output": st.median(r["output"] for r in sel),
                "mean_requests": round(st.mean(r["requests"] for r in sel), 3),
                "median_wall_s": st.median(r["wall_s"] for r in sel),
                "accuracy": round(st.mean(r["accuracy"] for r in sel), 4),
                "errors": sum(1 for r in sel if r["is_error"]),
                "paired_median_delta_vs_native": round(st.median(ratios), 4) if ratios else None,
                "paired_ci95": _boot_ci(ratios),
                "routes": {k: sum(1 for r in sel if r["route"] == k) for k in sorted({r["route"] for r in sel})},
            }
        rep["arms"][arm] = entry
    (out / "report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    lines = [f"# Bateria de tokens INTELLIGENTIA 003", "",
             ("**Tokens reais da CLI** (apiKeySource=none)." if rep["is_real"] else
              "**ATENÇÃO: NÃO SÃO TOKENS REAIS** (autoteste ou fonte desconhecida)."), "",
             "| Braço | Tam. | n | Tokens (mediana) | Δ pareado vs nativo | IC95 | Sem cache | Cache lido | Req. | Tempo | Exatidão |",
             "|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|"]
    for arm, e in rep["arms"].items():
        for size, v in e.items():
            d = v["paired_median_delta_vs_native"]
            lines.append(f"| {arm} | {size} | {v['n']} | {v['median_total']:.0f} | "
                         f"{'—' if d is None else f'{d:+.1%}'} | {v['paired_ci95'] or '—'} | "
                         f"{v['median_uncached']:.0f} | {v['median_cache_read']:.0f} | {v['mean_requests']} | "
                         f"{v['median_wall_s']:.1f} s | {v['accuracy']:.2f} |")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


# ----------------------------------------------------------------------------- autoteste (CLI falsa)
FAKE = r'''
import json, sys, re, random
if "--version" in sys.argv:
    print("fake 0"); sys.exit(0)
prompt = sys.stdin.read()
ids = re.findall(r"id (f\d+)", prompt)
args = sys.argv
src = "none"
print(json.dumps({"type": "system", "subtype": "init", "apiKeySource": src, "model": "fake"}))
n = 1 if "--max-turns" in args and args[args.index("--max-turns") + 1] == "1" else 2
ans = {i: "x" for i in ids}
for k in range(n):
    print(json.dumps({"type": "assistant", "message": {"id": f"m{k}", "content": [],
          "usage": {"input_tokens": 10, "cache_creation_input_tokens": len(prompt) // 4,
                    "cache_read_input_tokens": 1000 * k, "output_tokens": 50}}}))
print(json.dumps({"type": "result", "is_error": False, "num_turns": n, "duration_api_ms": 5,
      "result": "ok\n" + json.dumps({"answers": ans})}))
'''


def cmd_selftest(args):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        fake = td / "fake_claude.py"
        fake.write_text(FAKE, encoding="utf-8")
        if os.name == "nt":
            exe = td / "claude.cmd"
            exe.write_text(f'@"{sys.executable}" "{fake}" %*\n', encoding="utf-8")
        else:
            exe = td / "claude"
            exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n', encoding="utf-8")
            exe.chmod(0o755)
        src = Path(args.src) if args.src else Path(os.environ.get("ALPHA2_SRC", ""))
        if not (src / "ai_coordinator").exists():
            raise SystemExit("selftest precisa de --src apontando para um src/ com ai_coordinator/")
        ns = argparse.Namespace(**{**vars(args), "src": str(src), "out": str(td / "out"), "execute": True,
                                   "selftest": True, "claude_exe": str(exe), "sleep": 0, "reps": 1})
        global OWN_LOCK
        OWN_LOCK = str(td / "lock")
        rc = cmd_run(ns)
        assert rc == 0, rc
        cmd_report(ns)
        rows = [json.loads(x) for x in (td / "out" / "results.jsonl").read_text().splitlines()]
        rep = json.loads((td / "out" / "report.json").read_text())
        assert not rep["is_real"], "autoteste não pode se declarar real"
        assert {r["arm"] for r in rows} == set(ARMS)
        det = [r for r in rows if r["route"] == "DETERMINISTIC"]
        assert all(r["total"] == 0 and r["requests"] == 0 for r in det)
        assert all(r["accuracy"] == 0 for r in rows if r["route"] != "DETERMINISTIC"), "CLI falsa responde 'x'"
        print(json.dumps({"selftest": "ok", "rows": len(rows), "deterministic": len(det)}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("plan", "components", "run", "report", "selftest"))
    ap.add_argument("--src", help="raiz src/ do snapshot medido (ex.: candidata pós-CORRECTIO)")
    ap.add_argument("--out", default="intelligentia003-tokens")
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--arms", nargs="*", choices=ARMS)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--max-turns", type=int, default=12)
    ap.add_argument("--max-runs", type=int, default=40, help="teto de execuções (tarefa x braço); retries do fast à parte")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--sleep", type=float, default=5.0)
    ap.add_argument("--bridge-mcp-config", help="config MCP da ponte do Coordinator (opcional, braço coord)")
    ap.add_argument("--claude-exe")
    ap.add_argument("--execute", action="store_true", help="sem isto nada é enviado ao modelo")
    ap.add_argument("--confirm-veritas-idle", action="store_true")
    ap.add_argument("--veritas-lock")
    ap.add_argument("--ignore-process", nargs="*")
    ap.add_argument("--no-retry", action="store_true")
    ap.add_argument("--selftest", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.command in ("plan", "components", "run") and not args.src:
        ap.error("--src é obrigatório")
    return {"plan": cmd_plan, "components": cmd_components, "run": cmd_run, "report": cmd_report,
            "selftest": cmd_selftest}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
