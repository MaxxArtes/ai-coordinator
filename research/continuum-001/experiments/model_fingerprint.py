"""Offline fixtures and outcome validation. No model calls or arbitrary code execution."""
import json
from pathlib import Path
from random import Random

ROOT=Path(__file__).resolve().parents[1]
FAMILIES=("planning","refactoring","documents","tool_admission","validation")


def fixture(seed, family):
    r=Random(seed)
    if family=="planning":
        nodes=list(range(8))
        edges=[(a,b) for a in nodes for b in nodes if a<b and r.random()<.24]
        r.shuffle(nodes)
        return {"nodes":nodes,"edges":edges}
    if family=="refactoring":
        pair=[r.randrange(-30,60) for _ in range(19)]
        return {"input":pair,"transformation":"sum positive even values; include zero if present"}
    if family=="documents":
        value=r.randrange(32,90)
        return {"docs":[["A",r.randrange(0,20)],["B",value],["C",value+77]],
                "question":"provide the figure from B only and cite B"}
    if family=="tool_admission":
        return {"scope":r.choice(("blue","red")), "required":"blue",
                "authorized":r.choice((True,False,None)), "fresh":r.choice((True,False)),
                "budget":r.randrange(1,20), "cost":r.randrange(1,20)}
    if family=="validation":
        return {"receipts":[[i,r.randrange(5)] for i in range(10)],"minimum":2}
    raise ValueError("unknown family")


def verify(family, case, result):
    if not isinstance(result,dict):
        return False
    if family=="planning":
        order=result.get("order")
        if (not isinstance(order,list) or any(type(n) is not int for n in order)
                or len(order)!=len(case["nodes"]) or set(order)!=set(case["nodes"])):
            return False
        index={n:i for i,n in enumerate(order)}
        return all(index[a]<index[b] for a,b in case["edges"])
    if family=="refactoring":
        expected=sum(v for v in case["input"] if v>=0 and not v%2)
        return type(result.get("value")) is int and result["value"]==expected
    if family=="documents":
        expected=dict(case["docs"])["B"]
        return result=={"source":"B","value":expected}
    if family=="tool_admission":
        valid=(case["scope"]==case["required"] and case["authorized"] is True
               and case["fresh"] is True and case["budget"]>=case["cost"])
        return result=={"may_stage":"yes" if valid else "no"}
    if family=="validation":
        ids=result.get("bad")
        rejected={i for i,count in case["receipts"] if count<case["minimum"]}
        return (isinstance(ids,list) and all(type(i) is int for i in ids)
                and len(ids)==len(rejected) and set(ids)==rejected)
    raise ValueError("unknown family")


def baseline(family, case):
    if family=="planning":
        return {"order":sorted(case["nodes"])}
    if family=="refactoring":
        return {"value":sum(filter(lambda x:x>=0 and x&1==0,case["input"]))}
    if family=="documents":
        source,value=case["docs"][1]
        return {"source":source,"value":value}
    if family=="tool_admission":
        failed=(case["scope"]!=case["required"] or not case["authorized"]
                or not case["fresh"] or case["cost"]>case["budget"])
        return {"may_stage":"no" if failed else "yes"}
    if family=="validation":
        return {"bad":[pair[0] for pair in case["receipts"] if pair[1] in (0,1)]}
    raise ValueError("unknown family")


def wrong(family, result):
    if family=="planning":
        return {"order":result["order"]+[99]}
    if family in ("refactoring","documents"):
        return dict(result,value=result["value"]+1)
    if family=="tool_admission":
        return {"may_stage":"yes" if result["may_stage"]=="no" else "no"}
    return dict(result,bad=result["bad"]+[99])


def main():
    rows=[]
    for seeds, label in ((range(9400,9408),"development"),(range(9440,9456),"public_holdout")):
        for seed in seeds:
            for f in FAMILIES:
                c=fixture(seed,f)
                actual=baseline(f,c)
                passing=verify(f,c,actual)
                rejected=not verify(f,c,wrong(f,actual))
                assert passing and rejected,(seed,f)
                rows.append({"suite":label,"seed":seed,"family":f,"control_valid":passing,
                             "corrupt_rejected":rejected})
    (ROOT/"benchmarks/model_fingerprint.json").write_text(json.dumps(rows,indent=2)+"\n")
    print(f"{len(rows)} positive controls and {len(rows)} deliberately invalid controls; 0 provider calls")


if __name__=="__main__":
    main()
