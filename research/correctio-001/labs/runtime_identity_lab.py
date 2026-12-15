"""Operational identity lab (CORRECTIO §8).

Subcommands (each runs inside whatever ai_coordinator the interpreter imports; the driver picks it via PYTHONPATH):
  probe                      -> JSON: __version__, __file__, sha256 per loaded module, payload digest
  gate EXPECTED.json         -> compare the running payload with an expected manifest (MATCH / SAME_VERSION_DIFFERENT_PAYLOAD / VERSION_MISMATCH)
  optional                   -> import with `mcp` and `regex` blocked; try a regex search
  ledger-write DIR dup|clean -> write a quota ledger (synthetic keys) with or without an equivalent replay duplicate
  ledger-open DIR            -> open the ledger, then try an equivalent replay and a distinct authorization
  drive                      -> run everything across alpha.2 and the patched copy and print a JSON summary
Synthetic keys only, no network.
"""
from __future__ import annotations

import hashlib, importlib, json, os, pkgutil, subprocess, sys, tempfile

LABS = os.path.dirname(os.path.abspath(__file__))


def _payload() -> dict:
    import ai_coordinator
    pkg_dir = os.path.dirname(ai_coordinator.__file__)
    files = {}
    for root, _dirs, names in os.walk(pkg_dir):
        if "__pycache__" in root:
            continue
        for n in sorted(names):
            if n.endswith((".py", ".json", ".md", ".typed")):
                p = os.path.join(root, n)
                files[os.path.relpath(p, pkg_dir)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    loaded = sorted(m for m in sys.modules if m == "ai_coordinator" or m.startswith("ai_coordinator."))
    digest = hashlib.sha256("\n".join(f"{k} {v}" for k, v in sorted(files.items())).encode()).hexdigest()
    return {"version": ai_coordinator.__version__, "file": ai_coordinator.__file__, "files": files,
            "payload_sha256": digest, "loaded_modules": len(loaded)}


def probe() -> dict:
    import ai_coordinator
    for m in pkgutil.walk_packages(ai_coordinator.__path__, "ai_coordinator."):
        if m.name.endswith("mcp_server"):
            continue  # needs the optional `mcp` package
        importlib.import_module(m.name)
    return _payload()


def gate(expected_path: str) -> dict:
    exp = json.load(open(expected_path))
    cur = _payload()
    if cur["version"] != exp["version"]:
        verdict = "VERSION_MISMATCH"
    elif cur["payload_sha256"] == exp["payload_sha256"]:
        verdict = "MATCH"
    else:
        verdict = "SAME_VERSION_DIFFERENT_PAYLOAD"
    diff = sorted(k for k in set(cur["files"]) | set(exp["files"]) if cur["files"].get(k) != exp["files"].get(k))
    return {"verdict": verdict, "running_file": cur["file"], "version": cur["version"], "differing_files": diff,
            "allow_effectful_capabilities": verdict == "MATCH"}


class _Block:
    def __init__(self, names):
        self.names = set(names)

    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in self.names:
            raise ModuleNotFoundError(f"blocked by lab: {name}")
        return None


def optional() -> dict:
    sys.meta_path.insert(0, _Block({"mcp", "regex", "re2"}))
    out = {}
    try:
        import ai_coordinator  # noqa: F401
        from ai_coordinator import api, cli, storage, tool_broker  # noqa: F401
        out["core_import"] = "ok"
    except Exception as e:  # noqa: BLE001
        out["core_import"] = f"{type(e).__name__}: {e}"
        return out
    try:
        import ai_coordinator.mcp_server  # noqa: F401
        out["mcp_server_import"] = "ok"
    except Exception as e:  # noqa: BLE001
        out["mcp_server_import"] = type(e).__name__
    from ai_coordinator import tool_broker
    with tempfile.TemporaryDirectory() as ws:
        open(os.path.join(ws, "a.txt"), "w").write("alpha\nbeta\n")
        for use_regex in (False, True):
            try:
                from types import SimpleNamespace
                ctx = SimpleNamespace(project_root=ws, sandbox_root=None, coordinator_private_dir=None)
                r = tool_broker._builtin_workspace_search(ctx, {"pattern": "al.ha" if use_regex else "alpha", "regex": use_regex})
                out[f"search_regex_{use_regex}"] = "ok"
            except Exception as e:  # noqa: BLE001
                out[f"search_regex_{use_regex}"] = f"{type(e).__name__}: {str(e)[:90]}"
    return out


def _fx(d):
    sys.path.insert(0, LABS)
    import new01_replay_lab as L
    fx = L.Fixture(d)
    L.store_ts[0] = fx.ts
    return L, fx


def ledger_write(d: str, mode: str) -> dict:
    L, fx = _fx(d)
    st = fx.store()
    base = fx.signed()
    L.register(st, base)
    if mode == "dup":
        L.register(st, L.variant_of(base, " " + base.manifest.authorization_id))
    import sqlite3
    c = sqlite3.connect(fx.db_path)
    rows = c.execute("SELECT count(*), count(DISTINCT canonical_sha256) FROM global_dispatch_budgets").fetchone()
    return {"rows": rows[0], "distinct_canonical": rows[1]}


def ledger_open(d: str) -> dict:
    L, fx = _fx(d)  # new synthetic key per process; the replay uses this process's own fresh manifest pair
    out = {}
    try:
        st = fx.store()
        st._get_connection()
        out["open"] = "ok"
    except Exception as e:  # noqa: BLE001
        out["open"] = f"{type(e).__name__}: {str(e)[:110]}"
        return out
    base = fx.signed(f"auth-correctio-open-{os.getpid()}")
    try:
        L.register(st, base); out["distinct_new"] = "ACCEPTED"
    except Exception as e:  # noqa: BLE001
        out["distinct_new"] = type(e).__name__
    try:
        L.register(st, L.variant_of(base, base.manifest.authorization_id + " ")); out["equivalent_replay"] = "ACCEPTED_SECOND_BUDGET"
    except Exception as e:  # noqa: BLE001
        out["equivalent_replay"] = type(e).__name__
    import sqlite3
    c = sqlite3.connect(fx.db_path)
    out["unique_index"] = bool(c.execute("SELECT 1 FROM sqlite_master WHERE name='uq_budget_canonical_sha256'").fetchone())
    return out


SRC = {"alpha2": "/home/claude/correctio/src", "patched": "/tmp/cxall/src"}


def _run(src: str, *args) -> dict:
    env = dict(os.environ, PYTHONPATH=src)
    p = subprocess.run([sys.executable, __file__, *args], env=env, capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        return {"exit": p.returncode, "stderr": p.stderr[-400:]}
    return json.loads(p.stdout)


def drive() -> dict:
    res = {"python": sys.version.split()[0]}
    tmp = tempfile.mkdtemp(prefix="correctio_identity_")
    probes = {k: _run(v, "probe") for k, v in SRC.items()}
    for k, v in probes.items():
        json.dump(v, open(os.path.join(tmp, f"{k}.json"), "w"))
    res["identity"] = {k: {"version": v["version"], "file": v["file"], "payload_sha256": v["payload_sha256"],
                           "files": len(v["files"]), "loaded_modules": v["loaded_modules"]} for k, v in probes.items()}
    res["same_version_different_payload"] = (probes["alpha2"]["version"] == probes["patched"]["version"]
                                            and probes["alpha2"]["payload_sha256"] != probes["patched"]["payload_sha256"])
    # report says "patched candidate", operation actually runs alpha.2 (and the reverse)
    res["gate_report_patched_running_alpha2"] = _run(SRC["alpha2"], "gate", os.path.join(tmp, "patched.json"))
    res["gate_report_patched_running_patched"] = _run(SRC["patched"], "gate", os.path.join(tmp, "patched.json"))
    res["optional_deps_blocked"] = {k: _run(v, "optional") for k, v in SRC.items()}
    dup, clean = os.path.join(tmp, "dup"), os.path.join(tmp, "clean")
    os.makedirs(dup); os.makedirs(clean)
    res["ledger_written_by_alpha2"] = {"dup": _run(SRC["alpha2"], "ledger-write", dup, "dup"),
                                       "clean": _run(SRC["alpha2"], "ledger-write", clean, "clean")}
    res["upgrade_patched_opens_dup"] = _run(SRC["patched"], "ledger-open", dup)
    res["upgrade_patched_opens_clean"] = _run(SRC["patched"], "ledger-open", clean)
    res["rollback_alpha2_opens_clean_after_patched"] = _run(SRC["alpha2"], "ledger-open", clean)
    return res


if __name__ == "__main__":
    cmd = sys.argv[1]
    fn = {"probe": probe, "gate": gate, "optional": optional, "ledger-write": ledger_write,
          "ledger-open": ledger_open, "drive": drive}[cmd]
    print(json.dumps(fn(*sys.argv[2:]), ensure_ascii=True, indent=1))
