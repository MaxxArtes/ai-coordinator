"""Reattribute published provider counters; model transport bytes separately."""
import json
from pathlib import Path


def published(path):
    source=json.loads(path.read_bytes())
    categories=("input","cache_creation","cache_read","output","total")
    result={}
    for arm in sorted({r["arm"] for r in source["rows"]}):
        rows=[r for r in source["rows"] if r["arm"]==arm]
        result[arm]={k:sum(r["tokens"][k] for r in rows) for k in categories}
        result[arm]["n"]=len(rows)
        result[arm]["bridge_operations"]=sum(r["bridge_verified"] for r in rows)
        for r in rows:
            assert sum(r["tokens"][k] for k in categories[:-1])==r["tokens"]["total"]
    delta={k:result["E"][k]-result["A"][k] for k in categories}
    return dict(arms=result,e_minus_a=delta)


def payloads():
    """Category-labelled fixture, never produce a token estimate."""
    fixture={
        "tool_schema":"tool definition label and argument contract."*70,
        "intermediate_calls":"synthetic result with status and trigger."*34,
        "repeated_context":"immutable project briefing."*240,
        "receipts":"result id, provenance and audit summary."*85,
        "coordination":"job handoff with decision and dependencies."*38,
        "search_results":"synthetic row and source reference."*125,
        "resend":"duplicate material for the next executor."*55,
        "shared_memory":"versioned knowledge reference and evidence."*20,
    }
    controls={"complete":(1,1,1,1,1,1,1,1),
              "combined":(1,.5,.25,.20,.60,.40,0,1.20)}
    rows=[]
    for name,ratios in controls.items():
        for (category,text),ratio in zip(fixture.items(),ratios,strict=True):
            before=len(text.encode())
            rows.append(dict(arm=name,category=category,bytes=round(before*ratio),tokens=None))
    return rows


if __name__=="__main__":
    print(json.dumps(dict(published=published(Path("data/qb002_public_metrics.json")),
                          synthetic_budget=payloads()),indent=2))
