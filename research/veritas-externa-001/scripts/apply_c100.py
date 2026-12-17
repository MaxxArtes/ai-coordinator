"""Aplica P-C100 (contrato headless dos workers: flags proibidas por argumento, não por trecho do comando; flags com o mesmo efeito também recusadas).
Uso: python3 -I -B apply_c100.py <arvore>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1]) / "src/ai_coordinator"

def sub(path, old, new, count=1):
    s = path.read_text()
    n = s.count(old)
    if n != count:
        raise SystemExit(f"{path.name}: trecho encontrado {n} vezes (esperado {count})")
    path.write_text(s.replace(old, new))

c = root / "contracts.py"
sub(c, '''            "--approval-policy=always",
        ),''', '''            "--approval-policy=always",
            "--dangerously-bypass-approvals-and-sandbox",
            "--full-auto",
        ),''')
sub(c, '''            "--allow-all",
        ),''', '''            "--allow-all",
            "--allowedTools",
            "--allowed-tools",
            "--add-dir",
        ),''')
sub(c, '''    # 1. Prohibited flags check
    for forbidden in contract.disallowed_flags:
        if forbidden in command or forbidden in cmd_joined:
            raise ValueError(f"Flag proibida em execucao segura: {forbidden} ({client})")
''', '''    # 1. Prohibited flags check
    # P-C100: compara argumento a argumento. Procurar o trecho no comando inteiro
    # recusava o texto da tarefa (opencode recebe o prompt como argumento) e
    # qualquer caminho ou modelo com "-y" no nome.
    for forbidden in contract.disallowed_flags:
        for arg in command:
            text = str(arg)
            if text == forbidden or (forbidden.startswith("--") and text.startswith(forbidden + "=")):
                raise ValueError(f"Flag proibida em execucao segura: {forbidden} ({client})")
''')
sub(c, '''            elif arg.startswith("--sandbox="):
                val = arg.split("=", 1)[1]
                if val != "read-only":
                    raise ValueError(f"Override de sandbox proibido em execucao segura: {val} (codex)")
''', '''            elif arg.startswith("--sandbox="):
                val = arg.split("=", 1)[1]
                if val != "read-only":
                    raise ValueError(f"Override de sandbox proibido em execucao segura: {val} (codex)")
            # P-C100: -c/--config podem trocar sandbox e aprovacao por configuracao.
            if arg in ("-c", "--config") and idx + 1 < len(command):
                key, _, val = str(command[idx + 1]).partition("=")
                key, val = key.strip(), val.strip().strip("\\"'")
                if key == "sandbox_mode" and val != "read-only":
                    raise ValueError(f"Override de sandbox proibido em execucao segura: {val} (codex)")
                if key == "approval_policy" and val != "never":
                    raise ValueError(f"Override de aprovacao proibido em execucao segura: {val} (codex)")
''')
sub(c, '''            elif arg.startswith("--tools="):
                val = arg.split("=", 1)[1]
                if val not in ('""', "''", ""):
                    raise ValueError(f"Habilitacao de ferramentas proibida para worker headless: {val} (claude)")
''', '''            elif arg.startswith("--tools="):
                val = arg.split("=", 1)[1]
                if val not in ('""', "''", ""):
                    raise ValueError(f"Habilitacao de ferramentas proibida para worker headless: {val} (claude)")
            # P-C100: modo de permissao e configuracao MCP extras devolvem ferramentas ao worker.
            for flag, allowed in (("--permission-mode", ("default", "plan")), ("--mcp-config", ('{"mcpServers":{}}',))):
                val = None
                if arg == flag and idx + 1 < len(command):
                    val = str(command[idx + 1])
                elif arg.startswith(flag + "="):
                    val = arg.split("=", 1)[1]
                if val is not None and val not in allowed:
                    raise ValueError(f"Valor proibido para {flag} em worker headless: {val} (claude)")
''')
print("P-C100 aplicado em", sys.argv[1])
