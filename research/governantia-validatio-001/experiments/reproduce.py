"""Rebuild deterministic datasets and optionally rerun the Linux measurements."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

from experiments import defensive,distributed,efficiency,flow,governance,holdout,sqlite_reader_pressure


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path)
    parser.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    if args.verify:
        manifest=json.loads(Path("MANIFEST.json").read_bytes())
        for path,expected in manifest["files"].items():
            assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==expected,path
        g=unpack(Path("data/gov.json.gz"))
        h=unpack(Path("data/gov_holdout.json.gz"))
        d=unpack(Path("data/distribution.json.gz"))
        u=unpack(Path("data/human.json.gz"))
        assert (len(g),len(h),len(d),len(u))==(800,640,576,384)
        assert not any(x["violations"] for x in g+h)
        assert all(x["duplicate"]==0 and x["overlapping_leases"]==0 for x in d)
        assert all(x["all_delivered"] for x in u)
        print("integridade",len(manifest["files"]),"simulações",len(g+h+d+u))
    if args.output:
        args.output.mkdir(parents=True,exist_ok=True)
        simulated={"gov":governance.run(),"gov_holdout":holdout.run(),
                   "distribution":distributed.run(),"human":flow.run(),
                   "bytes":efficiency.bytes_run(),"defensive":defensive.decisions()}
        for name,rows in simulated.items():
            original=unpack(Path("data")/(name+".json.gz"))
            assert rows==original,name
        generated={**simulated,"sqlite":efficiency.sqlite_run(),"wal":sqlite_reader_pressure.run()}
        for name,rows in generated.items():
            raw=json.dumps(rows,separators=(",",":")).encode()
            (args.output/(name+".json.gz")).write_bytes(gzip.compress(raw,mtime=0))
        print("igualdade estrutural",len(simulated),"datasets; disco e CPU podem variar")


if __name__=="__main__":
    main()
