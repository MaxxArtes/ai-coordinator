"""Aplica P-R84 (D84-3) em storage.py: a pasta do coordenador (banco, copias, eventos) fica so para o dono.
Quem precisa compartilhar de proposito define AI_COORDINATOR_SHARED_ROOT=1."""
import sys
p = sys.argv[1]
s = open(p).read()
a = "        self.root = Path(root)\n        self.root.mkdir(parents=True, exist_ok=True)\n"
b = '''        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        # P-R84 (D84-3): banco, copias de seguranca e eventos ficavam legiveis por outras contas (0755/0644).
        if os.name == "posix" and os.environ.get("AI_COORDINATOR_SHARED_ROOT", "").strip() != "1":
            try:
                _st = os.stat(self.root)
                if _st.st_uid == os.getuid() and (_st.st_mode & 0o077):
                    os.chmod(self.root, 0o700)
            except OSError:
                pass
'''
assert s.count(a) == 1, s.count(a)
s = s.replace(a, b)
assert "\nimport os\n" in s
open(p, "w").write(s)
print("ok", p)
