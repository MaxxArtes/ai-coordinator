"""Record immutable source and artifact hashes for a research publication."""
from hashlib import sha256
import json
from pathlib import Path
import sys

items=sorted(p for p in Path(".").rglob("*") if p.is_file()
             and "__pycache__" not in p.parts and p.name!="MANIFEST.json")
Path("MANIFEST.json").write_text(json.dumps({"checkpoint":sys.argv[1],
    "reference":"89f3b4f5108ad03862566e50d536d1db8af4aadc",
    "files":{p.as_posix():sha256(p.read_bytes()).hexdigest() for p in items}},
    indent=2)+"\n",encoding="utf-8")
