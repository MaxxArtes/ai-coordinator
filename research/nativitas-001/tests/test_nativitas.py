import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE / "proto"))
import hookd
PY = sys.executable
OBS = REPO / "scripts/integratio/claude_tool_observer.py"
TOOLS = ["Read", "Grep", "Glob", "Edit", "Write", "Bash", "PowerShell", "mcp__x__workspace_read_lines",
         "mcp__x__read_batch", "mcp__x__other", "", "Task"]


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.cbin = os.path.join(cls.tmp, "hc")
        subprocess.run(["gcc", "-O2", "-o", cls.cbin, str(HERE / "proto/hook_client.c")], check=True)

    def _start(self, *extra):
        sock = os.path.join(self.tmp, f"s{time.time_ns()}.sock")
        p = subprocess.Popen([PY, "-I", str(HERE / "proto/hookd.py"), "--sock", sock, "--log",
                              os.path.join(self.tmp, "l.jsonl"), *extra], stdout=subprocess.PIPE, text=True)
        p.stdout.readline()
        self.addCleanup(lambda: (p.terminate(), p.wait()))
        return sock

    def test_same_decisions_as_real_observer(self):
        sock = self._start()
        for mode in ("cooperative", "mediated", "mediated_search"):
            for tool in TOOLS:
                payload = json.dumps({"tool_name": tool}).encode()
                a = subprocess.run([PY, "-I", str(OBS), "--log", os.path.join(self.tmp, "o.jsonl"), "--mode", mode],
                                   input=payload, capture_output=True)
                for cmd in ([self.cbin, sock, mode], [PY, "-I", "-S", str(HERE / "proto/hook_client.py"), sock, mode]):
                    b = subprocess.run(cmd, input=payload, capture_output=True)
                    self.assertEqual((a.returncode, a.stdout.strip()), (b.returncode, b.stdout.strip()), (mode, tool, cmd[0]))

    def test_fail_closed_when_down_or_bad_input(self):
        down = os.path.join(self.tmp, "nobody.sock")
        self.assertEqual(subprocess.run([self.cbin, down, "mediated"], input=b'{"tool_name":"Read"}').returncode, 2)
        sock = self._start()
        self.assertEqual(subprocess.run([self.cbin, sock, "mediated"], input=b"not json", capture_output=True).returncode, 2)

    def test_socket_private_to_user(self):
        sock = self._start()
        self.assertEqual(os.stat(sock).st_mode & 0o077, 0)

    def test_stat_cache_sees_same_size_edit(self):
        repo = os.path.join(self.tmp, "r"); os.makedirs(repo)
        subprocess.run(["git", "init", "-q", repo], check=True)
        Path(repo, "a.txt").write_text("xxxx")
        subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
        subprocess.run(["git", "-C", repo, "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "i"], check=True)
        g = hookd.GitState(repo, "stat_cache")
        self.assertFalse(g.snapshot()[1])
        Path(repo, "a.txt").write_text("yyyy")
        self.assertTrue(g.snapshot()[1])


if __name__ == "__main__":
    unittest.main()
