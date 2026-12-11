"""Real run: does PreToolUse updatedInput (Bash -> coord_exec) cut tokens with native semantics?"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bench import parse  # noqa: E402

HOOK = HERE.parent / "prototypes" / "eff002" / "bash_rewrite_hook.py"
SCRIPT = ("import sys\nfor i in range(1, 601):\n    print(f'progress {i}/600 compiling module_{i}.c ok')\n"
          "print('WARNING: 2 deprecated calls')\nprint('RESULT: code=42 checks=600')\n")
TASK = ("Run `python3 tools/selfcheck.py` once and reply with ONLY JSON "
        "{\"code\": N, \"checks\": N, \"exit\": N} taken from its output and exit status.")


def run(arm, model):
    ws = Path(tempfile.mkdtemp(prefix=f"bash-{arm}-"))
    (ws / "tools").mkdir()
    (ws / "tools/selfcheck.py").write_text(SCRIPT)
    logd = tempfile.mkdtemp()
    args = ["claude", "-p", TASK, "--model", model, "--output-format", "stream-json", "--verbose",
            "--max-turns", "6", "--no-session-persistence", "--strict-mcp-config", "--setting-sources", "local",
            "--disable-slash-commands", "--permission-mode", "dontAsk", "--tools", "Bash",
            "--allowedTools", "Bash"]
    if arm == "rewrite":
        args += ["--settings", json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": f"{sys.executable} {HOOK}"}]}]}})]
    t = time.monotonic()
    p = subprocess.run(args, cwd=ws, capture_output=True, text=True, timeout=200,
                       env=dict(os.environ, COORD_LOG_DIR=logd))
    (Path(logd) / "stream.jsonl").write_text(p.stdout)
    rec = parse(p.stdout)
    rec["stream"] = str(Path(logd) / "stream.jsonl")
    ans = rec.get("answer") or {}
    rec.update(arm=arm, wall_s=round(time.monotonic() - t, 2),
               correct=ans.get("code") == 42 and ans.get("checks") == 600 and ans.get("exit") == 0,
               full_logs=len(list(Path(logd).glob("coord-*.log"))))
    for line in p.stdout.splitlines():  # size of what the model actually saw
        m = json.loads(line)
        if m.get("type") == "user":
            for b in m["message"].get("content", []):
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    c = b.get("content")
                    rec["tool_result_bytes"] = rec.get("tool_result_bytes", 0) + len(json.dumps(c))
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    for r in range(a.reps):
        for arm in ("native", "rewrite"):
            rec = run(arm, a.model)
            rec["rep"] = r
            print(json.dumps({k: rec.get(k) for k in ("arm", "rep", "correct", "turns", "total_tokens",
                  "uncached_tokens", "tool_result_bytes", "duration_ms", "full_logs", "tool_errors")}), flush=True)
            with a.out.open("a") as fh:
                fh.write(json.dumps(rec, default=str) + "\n")
