"""E2: is the cached Git control still synchronous? Random edits then an immediate check (physical)."""
import json, os, random, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "proto")); sys.path.insert(0, str(Path(__file__).resolve().parent))
import hookd
from e1_bench import make_repo

G = ["-c", "user.email=a@b", "-c", "user.name=t"]


def truth(repo):
    head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", repo, "status", "--porcelain"], capture_output=True, text=True, check=True).stdout.strip())
    return head, dirty


def mutate(repo, rng, i):
    files = [os.path.join(r, f) for r, _, fs in os.walk(repo) if ".git" not in r for f in fs]
    kind = rng.choice(["edit_same_size", "edit", "untracked", "stage", "commit", "revert_clean", "branch", "delete", "touch_only"])
    f = rng.choice(files)
    if kind == "edit_same_size":
        b = bytearray(Path(f).read_bytes()); b[0] = ord("y") if b[0] == ord("x") else ord("x"); Path(f).write_bytes(bytes(b))
    elif kind == "edit":
        Path(f).write_text(Path(f).read_text() + f"z{i}\n")
    elif kind == "untracked":
        Path(repo, f"new{i}.txt").write_text("n")
    elif kind == "stage":
        subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
    elif kind == "commit":
        subprocess.run(["git", "-C", repo, *G, "commit", "-qam", f"c{i}", "--allow-empty"], check=True, capture_output=True)
    elif kind == "revert_clean":
        subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
        subprocess.run(["git", "-C", repo, *G, "commit", "-qm", f"r{i}", "--allow-empty"], check=True, capture_output=True)
    elif kind == "branch":
        subprocess.run(["git", "-C", repo, "checkout", "-q", "-B", f"b{i % 3}"], check=True, capture_output=True)
    elif kind == "delete":
        os.remove(f)
    elif kind == "touch_only":
        os.utime(f)
    return kind


def run(strategy, seed, steps=300):
    rng = random.Random(seed)
    with tempfile.TemporaryDirectory() as tmp:
        repo = os.path.join(tmp, "r"); make_repo(repo, 200)
        g = hookd.GitState(repo, strategy)
        bad, kinds = 0, {}
        for i in range(steps):
            k = mutate(repo, rng, i)
            got = g.snapshot()
            if got != truth(repo):
                bad += 1; kinds[k] = kinds.get(k, 0) + 1
        return {"strategy": strategy, "seed": seed, "checks": steps, "wrong": bad, "wrong_by_change": kinds,
                "git_spawns_per_check": round(g.git_spawns / steps, 2)}


if __name__ == "__main__":
    rows = [run(s, seed) for s in ("sync", "index_cache", "stat_cache") for seed in (1, 2, 3)]
    Path(sys.argv[1], "e2_git_race.json").write_text(json.dumps(rows, indent=1))
    for r in rows: print(r)
