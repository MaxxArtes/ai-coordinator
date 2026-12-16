"""Verificações objetivas de acessibilidade/legibilidade de saída de terminal (heurísticas declaradas)."""
import re
ANSI = re.compile(r"\x1b\[[0-9;]*m")
BOX = set("─│┌┐└┘├┤┬┴┼═║╔╗╚╝█▓▒░")


def lint(text, rc=None, is_error=False):
    lines = text.splitlines() or [""]
    r = dict(
        chars=len(text), lines=len(lines), max_width=max(len(l) for l in lines),
        ansi=bool(ANSI.search(text)), box_drawing=any(ch in BOX for ch in text),
        traceback="Traceback (most recent call last)" in text,
        json_only=text.strip().startswith(("{", "[")),
    )
    r["wide_over_100"] = r["max_width"] > 100
    if is_error:
        r["nonzero_exit"] = rc not in (0, None)
        # "acionável" = diz o que fazer: cita um comando/opção, ou verbo de instrução
        r["actionable"] = bool(re.search(r"(--[a-z][a-z-]+|\buse\b|\bconsulte\b|\btente\b|\brode\b|\bexecute\b|usage:|uso:)", text, re.I))
        r["first_line"] = lines[-1][:160] if r["traceback"] else lines[0][:160]
    return r
