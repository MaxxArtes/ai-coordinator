import json,sys
rows=json.load(open(sys.argv[1]))
ks=["lost","dup_effects","stale_accepted","stale_rejected","effect_after_cancel","compensations","conflicts"]
print("backend,variant,"+",".join("sum_"+k for k in ks))
seen=[]
for r in rows:
    if (r["backend"],r["variant"]) not in seen: seen.append((r["backend"],r["variant"]))
for b,v in seen:
    sub=[r for r in rows if r["backend"]==b and r["variant"]==v]
    print(f"{b},{v},"+",".join(str(sum(r[k] for r in sub)) for k in ks))
