"""Resumo de DUET-056: primeira e última janela por árvore."""
import json, glob, os, sys
O = sys.argv[1]
print("árvore | ops 1ª→última janela | queda | busca p50 1ª→última (ms) | busca p95 última | checkpoint p50 | bootstrap p50 | captura p50 | disco final KB | bytes por captura | RSS máx MB | erros")
for t in ("m", "mint", "a2", "a2int53", "mi", "miintf54"):
    p = f"{O}/soak_{t}.json"
    if not os.path.exists(p): continue
    r = json.load(open(p)); w = r["windows"]; a, z = w[0], w[-1]
    tot = sum(x["ops"] for x in w)
    print(f"{t} | {a['ops']}→{z['ops']} | {100*(z['ops']-a['ops'])/a['ops']:+.0f}% | {a.get('find_p50')}→{z.get('find_p50')} | {z.get('find_p95')} | "
          f"{a.get('checkpoint_p50')}→{z.get('checkpoint_p50')} | {a.get('bootstrap_p50')}→{z.get('bootstrap_p50')} | {a.get('capture_p50')}→{z.get('capture_p50')} | "
          f"{z['disk_bytes']//1024} | {z['disk_bytes']//max(1,z['captures'])} | {z['rss_max_kb']//1024} | {sum(r['errors'].values())} (ops totais {tot}, capturas {z['captures']})")
