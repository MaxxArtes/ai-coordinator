"""Refresh hashes without changing the pinned ancestry of the lab."""
import argparse
import hashlib
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("checkpoint")
args = parser.parse_args()
path = Path("MANIFEST.json")
data = json.loads(path.read_text(encoding="utf-8"))
data["checkpoint"] = args.checkpoint
data["files"] = {
    item.as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
    for item in sorted(Path(".").rglob("*"))
    if item.is_file() and "__pycache__" not in item.parts and item != path
}
path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
