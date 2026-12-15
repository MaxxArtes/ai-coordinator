"""Repack a trusted laboratory sdist with deterministic tar metadata."""
import gzip
from pathlib import PurePosixPath
import tarfile


def normalized(source, destination, epoch):
    with tarfile.open(source) as incoming:
        members = incoming.getmembers()
        names = set()
        for item in members:
            path = PurePosixPath(item.name)
            if (not path.parts or path.is_absolute() or ".." in path.parts
                    or path.as_posix() != item.name.rstrip("/") or path in names
                    or not (item.isdir() or item.isfile())):
                raise ValueError("Unsupported sdist member")
            names.add(path)
        with destination.open("xb") as raw:
            with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=epoch) as compressed:
                with tarfile.open(fileobj=compressed,mode="w",format=tarfile.PAX_FORMAT) as outgoing:
                    for item in sorted(members,key=lambda member:member.name):
                        entry = tarfile.TarInfo(item.name)
                        entry.type = tarfile.DIRTYPE if item.isdir() else tarfile.REGTYPE
                        entry.mode = 0o755 if item.isdir() or item.mode & 0o111 else 0o644
                        entry.mtime = epoch
                        if item.isfile():
                            entry.size = item.size
                            with incoming.extractfile(item) as content:
                                outgoing.addfile(entry,content)
                        else:
                            outgoing.addfile(entry)
