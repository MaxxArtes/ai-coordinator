"""Test deterministic sdist repackaging and offline round-trip to wheel."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.common import environment, sha
from experiments.package_lab import audit_wheel, build, project_copy, sdist_build, sdist_contents
from prototypes.normalize_sdist import normalized


def run(source):
    with TemporaryDirectory(prefix="modularitas-sdist-") as temporary:
        root = Path(temporary)
        env = environment(root)
        raw, canonical = [], []
        for index in (1,2):
            project = root / f"project-{index}"
            project_copy(source,project)
            raw_archive = sdist_build(project,root/f"raw-{index}",env)
            raw.append(raw_archive)
            target = root / f"normalized-{index}"
            target.mkdir()
            archived = target / raw_archive.name
            normalized(raw_archive,archived,int(env["SOURCE_DATE_EPOCH"]))
            assert sdist_contents(archived) == sdist_contents(raw_archive)
            canonical.append(archived)
        raw_wheel = build(raw[0],root/"raw-wheel",env,root)
        canonical_wheel = build(canonical[0],root/"canonical-wheel",env,root)
        assert sha(canonical[0]) == sha(canonical[1])
        assert audit_wheel(raw_wheel) == audit_wheel(canonical_wheel)
        assert sha(raw_wheel) == sha(canonical_wheel)
        return dict(raw_hashes=[sha(p) for p in raw],normalized_hashes=[sha(p) for p in canonical],
                    wheel_sha256=sha(canonical_wheel),files_preserved=len(sdist_contents(canonical[0])),
                    canonical_wheel_equal=True,normalized_reproducible=True,
                    normalized_bytes=canonical[0].stat().st_size,raw_bytes=raw[0].stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("alpha",type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.alpha.resolve()),indent=2))
