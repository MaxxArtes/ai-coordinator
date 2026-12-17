"""Aplica P-T50 (DUET-050) por substituição de texto, para árvores em que o patch não entra limpo
(por exemplo main + P-M37, que intercala @anticipated). Mesmo resultado do patch original."""
import re, sys
path = sys.argv[1]
s = open(path, encoding="utf-8").read()
assert "_compact_result" not in s, "P-T50 já aplicado"
HEADER = '''
try:  # dependencia opcional; sem ela create_server avisa como antes
    from mcp.types import CallToolResult, TextContent
except ImportError:  # pragma: no cover
    CallToolResult = TextContent = None  # type: ignore[assignment,misc]


def _compact_result(value: Any, wrap: bool = False) -> Any:
    """Mesmo dado de sempre, com o texto em JSON compacto em vez do JSON indentado do SDK.
    structuredContent continua igual ao que o SDK gerava."""
    data = json.loads(json.dumps(value, ensure_ascii=False, default=str))
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structured_content={"result": data} if wrap else data,
    )
'''
if "import sys\nfrom typing import Any\n" in s:  # main
    s = s.replace("import sys\nfrom typing import Any\n", "import json\nimport sys\nfrom typing import Annotated, Any\n" + HEADER, 1)
else:  # alpha.2: json ja importado, typing com mais nomes
    old = "import sys\nfrom typing import Any, Literal, TypedDict\n"
    assert old in s and "import json\n" in s, "cabecalho desconhecido"
    s = s.replace(old, "import sys\nfrom typing import Annotated, Any, Literal, TypedDict\n" + HEADER, 1)
# so as 8 ferramentas centrais de create_server; as ferramentas da ponte (alpha.2) ficam como estao
cut = s.index("\n    return server\n")
s, tail = s[:cut], s[cut:]
n_ann = 0
for old, new in [("-> dict[str, Any]:\n", "-> Annotated[CallToolResult, dict[str, Any]]:\n"),
                 ("-> list[dict[str, Any]]:\n", "-> Annotated[CallToolResult, list[dict[str, Any]]]:\n")]:
    n_ann += s.count(old); s = s.replace(old, new)
calls = {"bootstrap": False, "active_tasks": True, "new_task": False, "resume": False,
         "checkpoint": False, "routes": False, "plan": False}
n_ret = 0
for name, wrap in calls.items():
    pat = re.compile(r"return (coordinator\.%s\([^\n]*\))\n" % name)
    s, k = pat.subn(lambda m: "return _compact_result(%s%s)\n" % (m.group(1), ", wrap=True" if wrap else ""), s)
    n_ret += k
s, k = re.subn(r"return coordinator\.delegate\(\n(.*?)\n(\s*)\)\n", r"return _compact_result(coordinator.delegate(\n\1\n\2))\n", s, flags=re.S)
n_ret += k
s = s + tail
assert n_ann == 8 and n_ret == 8, (n_ann, n_ret)
open(path, "w", encoding="utf-8").write(s)
print("P-T50 aplicado:", n_ann, "anotações,", n_ret, "retornos")
