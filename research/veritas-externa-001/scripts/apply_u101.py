"""Aplica P-U101 (uso informado pelo worker: custo e tokens só valem se forem números finitos e não negativos;
JSON do worker sem NaN, Infinity nem chave repetida; avaliação de rotas sem custo ou tempo inválido).
Uso: python3 -I -B apply_u101.py <arvore>"""
import re, sys, pathlib
root = pathlib.Path(sys.argv[1]) / "src/ai_coordinator"

def sub(path, old, new, count=1):
    s = path.read_text()
    n = s.count(old)
    if n != count:
        raise SystemExit(f"{path.name}: trecho encontrado {n} vezes (esperado {count})")
    path.write_text(s.replace(old, new))

rt = root / "runtime.py"
sub(rt, "import json\n", "import json\nimport math\n")
s = rt.read_text()
a = s.index("def usage(client, stdout):")
b = s.index("\ndef ", a + 10)
body = s[a:b]
body2, n = re.subn(r"isinstance\(([^()]*(?:\([^()]*\))?[^()]*),\(int,float\)\)", r"_u101_valid(\1)", body)
if n < 2:
    raise SystemExit(f"runtime.py: usage() com {n} verificações numéricas (esperado >= 2)")
s = s[:a] + body2 + s[b:]
helpers = '''def _u101_valid(value):
    """P-U101: custo, tokens e tempo informados só valem como número finito e não negativo (bool não conta)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def _u101_clean(result):
    """P-U101: tira do uso informado pelo worker os campos de custo e tokens que não são números válidos."""
    if not isinstance(result, dict):
        return {}
    for key in list(result):
        if (key == "cost" or key.endswith("tokens") or key.endswith("_usd")) and not _u101_valid(result[key]):
            del result[key]
    return result


def _u101_reject_constant(name):
    raise ValueError(f"constante JSON nao padrao: {name}")


def _u101_pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"chave JSON repetida: {key}")
        seen[key] = value
    return seen


'''
s = s.replace("def usage(client, stdout):", helpers + "def usage(client, stdout):", 1)
wrapper = '''_u101_usage_raw = usage


def usage(client, stdout):
    """P-U101: uso informado pelo worker, sem custo ou tokens inválidos."""
    return _u101_clean(_u101_usage_raw(client, stdout))


def aggregate_usage(attempts):'''
assert s.count("def aggregate_usage(attempts):") == 1
s = s.replace("def aggregate_usage(attempts):", wrapper, 1)
rt.write_text(s)
sub(rt, "numbers=[v[key] for v in values if isinstance(v.get(key),(int,float))]",
    "numbers=[v[key] for v in values if _u101_valid(v.get(key))]")
sub(rt, "            obj=json.loads(cleaned)\n",
    "            obj=json.loads(cleaned,parse_constant=_u101_reject_constant,object_pairs_hook=_u101_pairs)\n")

cl = root / "cli.py"
sub(cl, '        if isinstance(row.get("elapsed_seconds"), (int, float)) and not isinstance(row.get("elapsed_seconds"), bool):\n',
    '        if runtime._u101_valid(row.get("elapsed_seconds")):\n')
sub(cl, '        if isinstance(usage_data.get("total_tokens"), (int, float)):\n',
    '        if runtime._u101_valid(usage_data.get("total_tokens")):\n')
sub(cl, '        if isinstance(usage_data.get("cost"), (int, float)):\n',
    '        if runtime._u101_valid(usage_data.get("cost")):\n')
print("P-U101 aplicado em", sys.argv[1])
