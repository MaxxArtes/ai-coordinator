"""P-U85 (VERITAS EXTERNA 001): uma lista unica de formas de segredo para todas as limpezas.

O projeto tinha quatro limpezas com coberturas diferentes (cli.scrub, storage.scrub, telemetry e resource_ledger)
e a memoria coletiva nao limpava nada. Cada limpeza continua fazendo o que fazia e depois passa o texto por
``scrub_text``; a memoria coletiva passa a usar ``scrub_text`` no conteudo e ``scrub_json_text`` no contexto e
na evidencia. Regras de desenho:
- o valor trocado nunca inclui aspas nem barra invertida, para que texto de json.dumps continue JSON valido;
- depois de ": " o valor sem aspas so sai se tiver digito (frases como "senha: trocar depois" ficam);
- valor sem aspas seguido de "(" e chamada de codigo (token = self.x.verify(...)) e fica.
"""
import re
from typing import Any

_KEY = (r"(?:[a-z0-9]+[_-])*(?:senha|password|passwd|pwd|secret|api[_-]?key|x-api-key|token|authtoken|"
        r"client[_-]?secret|private[_-]?key|access[_-]?key|authorization|cookie|set-cookie)(?:[_-][a-z0-9]+)*")

_PREFIXED = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{20,}|sk_(?:live|test)_[A-Za-z0-9]{16,}|rk_(?:live|test)_[A-Za-z0-9]{16,}"
    r"|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|glpat-[A-Za-z0-9_.-]{20,}"
    r"|(?:AKIA|ASIA)[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|xox[abprs]-[0-9A-Za-z-]{10,}"
    r"|GOCSPX-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{30,}|npm_[A-Za-z0-9]{30,}|(?:w2a|gw)-[0-9a-f]{64})\b")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_PEM = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----(?:[^-\"]|-(?!----END))*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|(?=\")|$)")
_WEBHOOK = re.compile(r"(https://(?:hooks\.slack\.com/services|discord(?:app)?\.com/api/webhooks)/)[A-Za-z0-9/_-]{10,}")
_URL_USERINFO = re.compile(r"(://[^:/@\s\"\\]+:)[^@\s\"\\]+@")
_AUTH_SCHEME = re.compile(r"(?i)\b(bearer|basic|token)\s+([A-Za-z0-9+/=._-]{16,})")
# Cabecalho HTTP: so um valor de 16+ caracteres sem espaco, para que frases ("cookie: nao usamos") fiquem.
_HEADER = re.compile(r"(?i)\b((?:authorization|cookie|set-cookie|x-api-key|proxy-authorization)\s*:\s*)(?![\"'\[])([^\s\"\\]{16,})")
_QUOTED = re.compile(r"(?i)([\"']?)\b(" + _KEY + r")\1(\s*[:=]\s*)(\"(?:[^\"\\\n]|\\.)*\"|'[^'\n]*')")
# A mesma forma dentro de texto ja serializado por json.dumps (aspas internas viram \\").
_QUOTED_ESC = re.compile(r'(?i)(\\")\b(' + _KEY + r')\\"(\s*[:=]\s*)\\"((?:[^"\\]|\\(?!"))*)\\"')
_UNQUOTED = re.compile(r"(?i)\b(" + _KEY + r")(\s*[=:]\s*)(?![\"'\[])([^\s'\"\\(),;&]{4,}+)(?!\()")

# Pre-filtro barato: so vale rodar as formas chave=valor se alguma palavra-chave vier seguida de ":" ou "=".
_KEY_NEAR_SEP = re.compile(r"(?:senha|passw|pwd|secret|api[_-]?key|token|client[_-]?secret|private[_-]?key|access[_-]?key"
                           r"|authorization|cookie)[a-z0-9_-]{0,40}\\?[\"']?\s*[:=]")

REDACTED = "[REDACTED_SECRET]"


def _unquoted(token: str):
    def repl(m: "re.Match[str]") -> str:
        key, sep, value = m.group(1), m.group(2), m.group(3)
        if value in (REDACTED, "[REDACTED]") or value.startswith("[REDACTED"):
            return m.group(0)
        if "=" in sep or any(ch.isdigit() for ch in value):
            return key + sep + token
        return m.group(0)
    return repl


def _quoted(token: str):
    def repl(m: "re.Match[str]") -> str:
        q, key, sep, value = m.group(1), m.group(2), m.group(3), m.group(4)
        inner = value[1:-1]
        if not inner or inner in (REDACTED, "[REDACTED]"):
            return m.group(0)
        return q + key + q + sep + value[0] + token + value[-1]
    return repl


def scrub_text(text: Any, token: str = REDACTED) -> Any:
    """Aplica todas as formas conhecidas. Texto que nao e str volta como veio."""
    if not isinstance(text, str) or not text:
        return text
    low = text.lower()
    has = lambda *hints: any(h in low for h in hints)
    if has("private key"):
        text = _PEM.sub("[REDACTED_PRIVATE_KEY]", text)
    if has("sk-", "sk_live", "sk_test", "rk_live", "rk_test", "ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_",
           "glpat-", "akia", "asia", "aiza", "xox", "gocspx-", "hf_", "npm_", "w2a-", "gw-"):
        text = _PREFIXED.sub(token, text)
    if has("eyj"):
        text = _JWT.sub(token, text)
    if has("hooks.slack", "discord"):
        text = _WEBHOOK.sub(lambda m: m.group(1) + token, text)
    if has("://"):
        text = _URL_USERINFO.sub(lambda m: m.group(1) + token + "@", text)
    if _KEY_NEAR_SEP.search(low):
        text = _QUOTED.sub(_quoted(token), text)
        if "\\" in text:
            text = _QUOTED_ESC.sub(lambda m: m.group(0) if m.group(4) in ("", REDACTED, "[REDACTED]")
                                   else m.group(1) + m.group(2) + '\\"' + m.group(3) + '\\"' + token + '\\"', text)
        text = _UNQUOTED.sub(_unquoted(token), text)
    if has("authorization", "cookie", "x-api-key"):
        text = _HEADER.sub(lambda m: m.group(1) + token, text)
    if has("bearer ", "basic ", "token "):
        text = _AUTH_SCHEME.sub(lambda m: m.group(1) + " " + token, text)
    return text


def scrub_json_text(text: Any, token: str = REDACTED) -> Any:
    """Para texto produzido por json.dumps: as trocas nunca tocam aspas nem barras, entao o JSON continua valido."""
    return scrub_text(text, token)
