"""Laboratory build identity: one payload digest comparable across wheel, sdist-built wheel and
installed distribution. Verdicts against an externally published manifest (not self-signed)."""
from base64 import urlsafe_b64encode
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

INSTALLER_FILES = {"RECORD", "INSTALLER", "REQUESTED", "direct_url.json"}


def _digest(entries):
    return sha256(json.dumps(sorted(entries), separators=(",", ":")).encode()).hexdigest()


def _kept(name):
    path = PurePosixPath(name)
    return not (path.parent.name.endswith(".dist-info") and path.name in INSTALLER_FILES) \
        and ".." not in path.parts and "__pycache__" not in path.parts


def wheel_identity(wheel):
    wheel = Path(wheel)
    with ZipFile(wheel) as archive:
        meta = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
        text = archive.read(meta).decode()
        entries = [(n, sha256(archive.read(n)).hexdigest()) for n in archive.namelist() if _kept(n)]
    fields = dict(line.split(": ", 1) for line in text.splitlines() if ": " in line and not line.startswith(" "))
    return dict(name=fields["Name"], version=fields["Version"], artifact_sha256=sha256(wheel.read_bytes()).hexdigest(),
                payload=_digest(entries), files=len(entries))


def installed_identity(site, name):
    site = Path(site)
    info = next(site.glob(f"{name.replace('-', '_')}-*.dist-info"))
    entries, record_ok = [], True
    for line in (info / "RECORD").read_text(encoding="utf-8").splitlines():
        path, digest, size = line.rsplit(",", 2)
        if not _kept(path):
            continue
        data = (site / path).read_bytes()
        calc = "sha256=" + urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
        record_ok &= calc == digest and len(data) == int(size)
        entries.append((path, sha256(data).hexdigest()))
    version = next(l.split(": ", 1)[1] for l in (info / "METADATA").read_text(encoding="utf-8").splitlines()
                   if l.startswith("Version: "))
    return dict(version=version, payload=_digest(entries), record_ok=record_ok, files=len(entries))


def verdict(published, observed):
    """published: manifest from the release pipeline; observed: wheel or installed identity."""
    if observed.get("record_ok") is False:
        return "TAMPERED_LOCAL"
    if observed["version"] != published["version"]:
        return "OTHER_VERSION"
    if observed["payload"] == published["payload"]:
        return "MATCH"
    return "SAME_VERSION_DIFFERENT_PAYLOAD"
