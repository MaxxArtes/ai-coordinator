"""Observe OpenCode plugin tarball and npm offline resolution without registry writes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.common import environment, run


def package(source):
    with TemporaryDirectory(prefix="modularitas-npm-") as temporary:
        root = Path(temporary)
        env = environment(root)
        source = source / "plugins" / "opencode"
        manifest = json.loads((source/"package.json").read_text())
        builds = []
        for build in ("one","two"):
            output = root/build
            output.mkdir()
            result = run(["npm","pack","--offline","--ignore-scripts","--json","--cache",root/"cache",
                          "--pack-destination",output],env,source)
            item, = json.loads(result.stdout)
            path = output/item["filename"]
            builds.append((path,item))
        path, info = builds[0]
        assert sorted(item["path"] for item in info["files"]) == [
            "LICENSE","NOTICE","README.md","index.ts","package.json","skills/ai-coordinator/SKILL.md","src/index.ts"
        ]
        consumer = root/"consumer"
        consumer.mkdir()
        (consumer/"package.json").write_text('{"name":"lab-consumer","version":"1.0.0","private":true}')
        attempt = run(["npm","install","--offline","--ignore-scripts","--cache",root/"consumer-cache",path],
                      env,consumer,ok=False)
        assert attempt.returncode != 0 and "ENOTCACHED" in attempt.stderr
        assert not (consumer/"node_modules"/manifest["name"]).exists()
        return dict(package=manifest["name"],version=manifest["version"],bytes=info["size"],
                    dependencies=manifest["dependencies"],entry=manifest["exports"]["."],
                    files=[item["path"] for item in info["files"]], npm_version=run(["npm","--version"],env,root).stdout.strip(),
                    sha256=sha256(path.read_bytes()).hexdigest(), repeated_bytes_equal=path.read_bytes()==builds[1][0].read_bytes(),
                    offline_exit=attempt.returncode,reason="ENOTCACHED",installed=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("alpha",type=Path)
    args = parser.parse_args()
    print(json.dumps(package(args.alpha.resolve()),indent=2))
