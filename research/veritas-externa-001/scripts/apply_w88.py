"""Aplica P-W88 em streaming.py e cli.py (as duas versões de streaming.py e as três de cli.py).

Uso: python3 apply_w88.py <raiz_da_arvore>   (precisa de P-U85: módulo secret_scrub)
1. A resposta do worker é lida da saída crua guardada em memória (até 8 Mi caracteres), não da
   prévia limpa de 64 KiB: a limpeza dos logs deixa de alterar código e de quebrar o JSON do claude.
2. Resposta maior que o limite de captura falha com "Invalid output", em vez de ser cortada em silêncio.
3. O log em disco é limpo por linha inteira (bloco de chave privada só sai inteiro), com a lista
   única de P-U85 e depois as regras antigas: o corte em blocos deixa de partir um segredo.
"""
import sys

root = sys.argv[1].rstrip("/") + "/src/ai_coordinator/"


def patch(name, trocas):
    p = root + name
    s = open(p, encoding="utf-8").read()
    if "P-W88" in s:
        sys.exit(f"P-W88 ja aplicado em {name}")
    for a, b in trocas:
        assert s.count(a) == 1, (name, a)
        s = s.replace(a, b)
    open(p, "w", encoding="utf-8").write(s)


LINE_SCRUBBER = '''

# P-W88: o log sai por linha inteira, limpo pelas regras antigas e pela lista unica (P-U85).
try:
    from . import secret_scrub as _secret_scrub_w88
except ImportError:  # pragma: no cover - arvore sem P-U85
    _secret_scrub_w88 = None

_KEY_TAIL_W88 = re.compile(
    r"(?i)(?:bearer|basic|authorization|cookie|senha|passw|pwd|secret|api[_-]?key|token|private|"
    r"sk-|sk_|gh[pousr]_|github_pat_|glpat-|xox[abpr]-|hf_|AKIA|AIza|GOCSPX-|eyJ|://)[^\\n]{0,200}$"
)


class _LineScrubberW88:
    """Emite so linhas completas; uma linha enorme sai em pedacos cortados antes de qualquer chave."""

    def __init__(self, base: "StreamingScrubber", hold_max: int = 65_536, keep: int = 4_096):
        self.base = base
        self.hold_max = hold_max
        self.keep = keep
        self.buf = ""

    def _clean(self, text: str) -> str:
        # lista unica primeiro (nao corta valor entre aspas pela metade), depois as regras antigas
        if _secret_scrub_w88 is not None:
            text = _secret_scrub_w88.scrub_text(text, "[REDACTED]")
        return self.base.scrub(text)

    def feed(self, chunk: str) -> str:
        self.buf += chunk
        cut = self.buf.rfind("\\n") + 1
        pem = self.buf.rfind("-----BEGIN", 0, cut)
        if pem != -1 and "PRIVATE KEY" in self.buf[pem:pem + 80] and "-----END" not in self.buf[pem:cut]:
            cut = pem
            if len(self.buf) - pem > self.hold_max:
                self.buf = self.buf[pem + 10:]
                return "[REDACTED_PRIVATE_KEY]"
        if cut == 0 and len(self.buf) > self.hold_max:
            limite = len(self.buf) - self.keep
            cut = max(self.buf.rfind(c, 0, limite) for c in (" ", "\\t", ",", ";")) + 1
            m = _KEY_TAIL_W88.search(self.buf[max(0, cut - 256):cut])
            if m:
                cut = max(0, cut - 256) + m.start()
            if cut <= 0:
                cut = limite
                self.buf = self.buf[cut:]
                return "[REDACTED_OVERSIZED_LINE]"
        if cut <= 0:
            return ""
        out, self.buf = self.buf[:cut], self.buf[cut:]
        return self._clean(out)

    def flush(self) -> str:
        out, self.buf = self.buf, ""
        return self._clean(out) if out else ""
'''

patch("streaming.py", [
    ("    truncated: bool = False\n",
     "    truncated: bool = False\n"
     "    # P-W88: saida crua so em memoria, para extrair a resposta sem a limpeza dos logs\n"
     "    raw_stdout: Optional[str] = None\n"
     "    raw_stderr: Optional[str] = None\n"
     "    raw_truncated: bool = False\n"
     + LINE_SCRUBBER),
    ('    """Consumes stdout and stderr concurrently, scrubs in real time, and bounds memory."""\n',
     '    """Consumes stdout and stderr concurrently, scrubs in real time, and bounds memory."""\n\n'
     '    max_capture_chars = 8_388_608  # P-W88: limite da saida crua guardada para a resposta\n'),
    ("        stdout_scrubber = StreamingScrubber(exact_secrets=self.exact_secrets)\n"
     "        stderr_scrubber = StreamingScrubber(exact_secrets=self.exact_secrets)\n",
     "        stdout_scrubber = _LineScrubberW88(StreamingScrubber(exact_secrets=self.exact_secrets))\n"
     "        stderr_scrubber = _LineScrubberW88(StreamingScrubber(exact_secrets=self.exact_secrets))\n"),
    ("        stderr_acc: list[str] = []\n",
     "        stderr_acc: list[str] = []\n"
     "        raw = {\"stdout\": [], \"stderr\": [], \"n_stdout\": 0, \"n_stderr\": 0, \"truncated\": False}\n"),
    ("                    chunk = pipe.read(self.chunk_size)\n"
     "                    if not chunk:\n"
     "                        break\n",
     "                    chunk = pipe.read(self.chunk_size)\n"
     "                    if not chunk:\n"
     "                        break\n"
     "                    if raw[\"n_\" + key] + len(chunk) <= self.max_capture_chars:\n"
     "                        raw[key].append(chunk)\n"
     "                        raw[\"n_\" + key] += len(chunk)\n"
     "                    elif key == \"stdout\":\n"
     "                        raw[\"truncated\"] = True\n"),
    ("        return StreamConsumeResult(\n",
     "        return StreamConsumeResult(\n"
     "            raw_stdout=\"\".join(raw[\"stdout\"]),\n"
     "            raw_stderr=\"\".join(raw[\"stderr\"]),\n"
     "            raw_truncated=raw[\"truncated\"],\n"),
])

patch("cli.py", [
    ("                stdout, stderr = stream_res.stdout, stream_res.stderr\n",
     "                stdout, stderr = stream_res.stdout, stream_res.stderr\n"
     "                # P-W88: a resposta vem da saida crua; a limpa fica para logs e diagnostico\n"
     "                answer_out = stream_res.raw_stdout if getattr(stream_res, \"raw_stdout\", None) is not None else stdout\n"
     "                if getattr(stream_res, \"raw_truncated\", False) and stream_res.returncode == 0:\n"
     "                    raise ValueError(\"Invalid output: resposta maior que o limite de captura\")\n"),
    ('result = response_text(candidate["client"], stdout, final) if stream_res.returncode == 0 else ""',
     'result = response_text(candidate["client"], answer_out, final) if stream_res.returncode == 0 else ""'),
    ("metadata = runtime.usage(candidate['client'], stdout)",
     "metadata = runtime.usage(candidate['client'], answer_out)"),
])
print("ok", root)
