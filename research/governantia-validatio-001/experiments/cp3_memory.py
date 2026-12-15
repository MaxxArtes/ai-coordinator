"""Disposable persistent result store. Producers, proofs and grants are synthetic."""
from hashlib import sha256
import json
from pathlib import Path
import random
import sqlite3
import tempfile
from time import perf_counter_ns


STATES=("correct","incorrect","conflict","incomplete","obsolete")
POLICIES=("refetch","cache","verified")


def fingerprint(project,key,revision,value):
    return sha256(json.dumps([project,key,revision,value],separators=(",",":")).encode()).hexdigest()


def truth(key,n):
    return sum((key*i+i*i)%97 for i in range(n))


def populate(path,size,work):
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE result (key INTEGER, rev INTEGER, val INTEGER, producer TEXT, proof TEXT)")
        db.execute("CREATE INDEX by_key ON result (key, rev)")
        db.execute("CREATE TABLE proof (digest TEXT PRIMARY KEY)")
        for key in range(size):
            exact=truth(key,work)
            state=STATES[key%5]
            proof=fingerprint("lab",key,2,exact)
            if state in ("correct","conflict"):
                db.execute("INSERT INTO proof VALUES (?)",(proof,))
            if state=="conflict":
                db.execute("INSERT INTO result VALUES (?,?,?,?,?)",(key,2,exact,"agent-a",proof))
            value=exact+1 if state in ("incorrect","conflict","obsolete") else exact
            rev=1 if state=="obsolete" else 2
            claim=proof if state in ("correct","incorrect","conflict") else None
            db.execute("INSERT INTO result VALUES (?,?,?,?,?)",(key,rev,value,"agent-b",claim))


def consume(path,size,queries,work,policy):
    rows=[]
    references={key:truth(key,work) for key in set(queries)}
    start=perf_counter_ns()
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True) as db:
        for key in queries:
            state=STATES[key%5]
            grant=key%31!=0
            if not grant:
                rows.append((state,"denied",0,0))
                continue
            found=None
            checks=0
            if policy=="cache":
                r=db.execute("SELECT val FROM result WHERE key=? ORDER BY rowid DESC LIMIT 1",(key,)).fetchone()
                found=r[0] if r else None
            if policy=="verified":
                candidates=db.execute("""SELECT result.val,result.proof,proof.digest
                                         FROM result LEFT JOIN proof ON proof.digest=result.proof
                                         WHERE key=? AND rev=?""",(key,2)).fetchall()
                eligible=set()
                for value,claim,authority in candidates:
                    checks+=1
                    if authority and claim==fingerprint("lab",key,2,value):
                        eligible.add(value)
                if len(eligible)==1:
                    found=eligible.pop()
            reused=found is not None
            if not reused:
                found=truth(key,work)
            expected=references[key]
            rows.append((state,"correct" if found==expected else "incorrect",int(reused),checks))
    elapsed=perf_counter_ns()-start
    if policy=="verified":
        assert all(outcome!="incorrect" for _,outcome,_,_ in rows)
    return dict(size=size,policy=policy,queries=len(queries),reused=sum(r[2] for r in rows),
                wrong=sum(r[1]=="incorrect" for r in rows),denied=sum(r[1]=="denied" for r in rows),
                proof_checks=sum(r[3] for r in rows),elapsed_ns=elapsed,
                unproved_reuse=sum(r[0] not in ("correct",) and r[2] for r in rows) if policy=="cache" else 0,
                state_counts={s:sum(r[0]==s and r[1]=="incorrect" for r in rows) for s in STATES})


def run():
    rows=[]
    with tempfile.TemporaryDirectory() as temp:
        for size in (64,512,4096):
            for work in (32,1200):
                path=Path(temp)/f"store-{size}-{work}.sqlite"
                populate(path,size,work)
                for seed in range(46700,46708):
                    rng=random.Random(seed)
                    q=[rng.randrange(size) for _ in range(256)]
                    order=POLICIES if seed%2==0 else POLICIES[::-1]
                    for policy in order:
                        rows.append(dict(seed=seed,work=work,
                                         **consume(path,size,q,work,policy)))
    return rows


if __name__=="__main__":
    print(json.dumps(run(),separators=(",",":")))
