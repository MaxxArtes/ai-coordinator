"""DUET-079: troca 1 bit de uma letra dentro do objetivo ou do snapshot de uma tarefa, direto no arquivo do banco,
de modo que o texto continue valido. Classifica a releitura: detectado (StoreIntegrityError com a tarefa),
silencioso (alguma tarefa volta diferente sem erro), sem efeito (copia antiga na pagina livre) ou outro erro.
Uso: e79_text_bitflip.py TREE OUT N"""
import json, os, random, shutil, sqlite3, sys, tempfile
from collections import Counter
from pathlib import Path
TREE, OUT, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
sys.path.insert(0, str(Path(TREE) / "src"))
os.environ.pop("AI_COORDINATOR_ROLE", None)
from ai_coordinator.storage import Store
try:
    from ai_coordinator.storage import StoreIntegrityError
except ImportError:  # bases sem P-D57
    class StoreIntegrityError(Exception):
        task_id = None
res = {"tree": TREE, "trials": []}
with tempfile.TemporaryDirectory() as td:
    td = Path(td); proj = td / "proj"; proj.mkdir(); root = td / "root"
    s = Store(root); ids = []; orig = {}
    for i in range(40):
        t = s.new(str(proj), f"objetivo numero {i:02d}: preparar o relatorio mensal de vendas", mirror=False)
        t = s.checkpoint(t["id"], t["revision"], {"next_step": f"passo {i:02d}: conferir a planilha de vendas e mandar para revisao",
                                                  "decisions": [f"decisao {i:02d}: manter o formato antigo"]})
        ids.append(t["id"])
    for ident in ids:
        v = s.task(ident); orig[ident] = (v["goal"], json.dumps(v["snapshot"], sort_keys=True))
    s.db.execute("PRAGMA wal_checkpoint(TRUNCATE)"); s.db.close()
    db0 = (root / "coordination.sqlite").read_bytes()
    res["has_hash_column"] = b"content_sha256" in db0
    targets = []
    for i in range(40):
        for txt in (f"objetivo numero {i:02d}: preparar o relatorio mensal de vendas", f"passo {i:02d}: conferir a planilha de vendas e mandar para revisao", f"decisao {i:02d}: manter o formato antigo"):
            b = txt.encode(); start = 0
            while (k := db0.find(b, start)) >= 0:
                targets.append((i, txt.split()[0], k, len(b))); start = k + 1
    res["occurrences"] = len(targets)
    for seed in range(1, N + 1):
        rng = random.Random(seed); i, field, off, ln = rng.choice(targets)
        letters = [off + j for j in range(ln) if 97 <= db0[off + j] <= 122]
        pos = rng.choice(letters); db = bytearray(db0); db[pos] ^= 0x01
        w = td / f"w{seed}"; shutil.copytree(root, w); (w / "coordination.sqlite").write_bytes(bytes(db))
        trial = {"seed": seed, "task_index": i, "field": field, "offset": pos}
        try:
            st = Store(w); changed = []; detected = []; other = []
            for ident in ids:
                try:
                    v = st.task(ident)
                    if (v["goal"], json.dumps(v["snapshot"], sort_keys=True)) != orig[ident]: changed.append(ident)
                except StoreIntegrityError as e:
                    detected.append(ident if e.task_id == ident else "outra:" + str(e.task_id))
                except Exception as e:
                    other.append(type(e).__name__)
            st.db.close()
            alvo = ids[i]
            if other: c = "outro_erro"
            elif detected and not changed: c = "detectado" if detected == [alvo] else "detectado_tarefa_errada"
            elif changed: c = "silencioso"
            else: c = "sem_efeito"
            trial.update(classe=c, mudou=len(changed), detectou=detected, outros=other)
        except StoreIntegrityError as e:
            trial.update(classe="recusa_na_abertura", detalhe=str(e)[:80])
        except Exception as e:
            trial.update(classe="erro_" + type(e).__name__, detalhe=str(e)[:80])
        res["trials"].append(trial); shutil.rmtree(w)
res["summary"] = dict(Counter(t["classe"] for t in res["trials"]))
res["por_campo"] = {f: dict(Counter(t["classe"] for t in res["trials"] if t["field"] == f)) for f in ("objetivo", "passo", "decisao")}
json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1)
print(Path(TREE).name, "ocorrencias", res["occurrences"], res["summary"], res["por_campo"])
