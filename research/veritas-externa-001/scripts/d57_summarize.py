import json, glob, os, sys, re
O = sys.argv[1]; pat = re.compile(sys.argv[2] if len(sys.argv) > 2 else ".")
def flat(d, p=""):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items(): out.update(flat(v, p + str(k) + "."))
    elif isinstance(d, list): out[p[:-1]] = f"list[{len(d)}]"
    else: out[p[:-1]] = d
    return out
for f in sorted(glob.glob(f"{O}/*.json")):
    n = os.path.basename(f)[:-5]
    if not pat.search(n): continue
    print("==", n, {k: v for k, v in flat(json.load(open(f))).items() if k != "tree" and not k.endswith("stderr_tail")})
