"""DUET-042d: peak memory of workspace_read_file on a large sparse file placed in a
worker root. Each tree runs in its own process. Usage: TREE SIZE_MB"""
import os, resource, sys, tempfile, types
from pathlib import Path
tree, size_mb = sys.argv[1], int(sys.argv[2])
sys.path.insert(0, os.path.join(tree, "src"))
from ai_coordinator import tool_broker as TB
root = Path(tempfile.mkdtemp(prefix="s42d_")); priv = root / ".p"; priv.mkdir()
f = root / "big.bin"
with open(f, "wb") as h:
    h.truncate(size_mb * 1024 * 1024)
ctx = types.SimpleNamespace(project_root=root, sandbox_root=root, coordinator_private_dir=priv)
before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
r = TB._builtin_workspace_read_file(ctx, {"path": "big.bin"})
after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
os.unlink(f)
print(f"{tree} size_mb={size_mb} bytes_returned={r['bytes_read']} peak_rss_growth_mb={(after-before)/1024:.0f}")
