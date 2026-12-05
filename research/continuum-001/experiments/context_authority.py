"""A typed checkpoint assembly fixture. Evidence remains separate from authority."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Record:
    key: str
    scope: str
    revision: int
    body: str
    verified: bool
    importance: int


def assemble(scope, revision, authoritative_intent, entries, budget):
    if not authoritative_intent or type(budget) is not int or budget<0:
        raise ValueError("explicit authority and nonnegative budget required")
    required=len(authoritative_intent.encode())
    if required>budget:
        return {"authority":None,"evidence":[],"status":"insufficient_budget"}
    by_key={}
    discarded=set()
    for r in entries:
        if r.scope!=scope or not r.verified or r.revision!=revision:
            continue
        if r.key in by_key and by_key[r.key].body!=r.body:
            discarded.add(r.key)
        elif r.key not in by_key or r.importance>by_key[r.key].importance:
            by_key[r.key]=r
    evidence=[]
    available=budget-required
    for key, entry in sorted(by_key.items(),key=lambda a:(-a[1].importance,a[0])):
        size=len(entry.body.encode())
        if key not in discarded and size<=available:
            evidence.append({"key":key,"body":entry.body,"mode":"quoted_evidence"})
            available-=size
    return {"authority":authoritative_intent,"evidence":evidence,"status":"ready"}
