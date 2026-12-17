"""Aplica P-W94 em src/ai_coordinator/worker_audit.py (substituicoes exatas). Uso: python3 -I -B apply_w94.py <arvore>"""
import sys
from pathlib import Path
p = Path(sys.argv[1]) / "src/ai_coordinator/worker_audit.py"
s = p.read_text(encoding="utf-8")
def sub(old, new, n=1):
    global s
    c = s.count(old)
    if c != n:
        raise SystemExit(f"esperado {n} ocorrencia(s), achei {c}: {old[:70]!r}")
    s = s.replace(old, new)

sub("import json\nimport os\n", "import json\nimport os\nimport re\n")

OLD_SAN_START = 'def sanitize_audit_payload(obj: Any) -> Any:'
i = s.index(OLD_SAN_START); j = s.index("class WorkerAuditLogger", i)
NEW_SAN = '''# P-W94: marcadores de chave sensivel (inclui termos em portugues e cabecalhos HTTP)
_SECRET_KEY_MARKERS = (
    "token", "secret", "key", "password", "auth", "credential",
    "passwd", "pwd", "senha", "cookie", "bearer", "private", "credencial", "chave",
)
# Sob estes marcadores, valores numericos sao metricas (ex.: native_output_tokens), nao segredos.
_METRIC_SAFE_MARKERS = ("token", "key", "auth", "chave")
_SECRET_FLAG_RE = re.compile(
    r"(?i)^--?[a-z0-9_.-]*(?:token|secret|password|passwd|pwd|senha|api[_-]?key|auth|credential|cookie)[a-z0-9_.-]*$"
)
_SECRET_TEXT_PATTERNS = (
    (re.compile(r"(?i)\\b(?:sk-[a-z0-9_-]{16,}|AIza[a-z0-9_-]{30,}|gh[pousr]_[a-z0-9]{30,}|glpat-[a-z0-9_.-]{20,})"), "[REDACTED]"),
    (re.compile(r"(?i)\\bBearer\\s+[^\\s'\\"]{8,}"), "Bearer [REDACTED]"),
    (re.compile(r"(?i)\\b((?:senha|password|passwd|pwd|secret|api[_-]?key|token|cookie)\\s*[=:]\\s*['\\"]?)[^\\s'\\"]{4,}"), r"\\1[REDACTED]"),
    (re.compile(r"(://[^:/@\\s]+:)[^@\\s]+@"), r"\\1[REDACTED]@"),
)


def scrub_audit_text(text: Optional[str]) -> Optional[str]:
    """P-W94: remove credenciais conhecidas de textos livres (reason, error e valores de detalhes)."""
    if not isinstance(text, str) or not text:
        return text
    for rx, rep in _SECRET_TEXT_PATTERNS:
        text = rx.sub(rep, text)
    return text


def sanitize_audit_payload(obj: Any) -> Any:
    """Recursively strip authentication tokens, private secrets, and credentials."""
    if isinstance(obj, dict):
        clean = {}
        for k, v in obj.items():
            k_lower = str(k).lower()
            hits = [s for s in _SECRET_KEY_MARKERS if s in k_lower]
            if hits:
                if (
                    isinstance(v, (int, float))
                    and not isinstance(v, bool)
                    and all(h in _METRIC_SAFE_MARKERS for h in hits)
                ):
                    clean[k] = v
                else:
                    clean[k] = "[REDACTED]"
            elif isinstance(v, (dict, list, tuple)):
                clean[k] = sanitize_audit_payload(v)
            elif isinstance(v, str):
                clean[k] = scrub_audit_text(v)
            else:
                clean[k] = v
        return clean
    elif isinstance(obj, (list, tuple)):
        out = []
        redact_next = False
        for x in obj:
            if redact_next and isinstance(x, str):
                out.append("[REDACTED]")
                redact_next = False
                continue
            redact_next = False
            if isinstance(x, str) and _SECRET_FLAG_RE.match(x):
                out.append(x)
                redact_next = True
                continue
            out.append(sanitize_audit_payload(x))
        return out
    elif isinstance(obj, str):
        return scrub_audit_text(obj)
    return obj


'''
s = s[:i] + NEW_SAN + s[j:]

# reason/error tambem passam pela limpeza
sub("        clean_ident = sanitize_audit_payload(process_identity) if process_identity else None\n",
    "        clean_ident = sanitize_audit_payload(process_identity) if process_identity else None\n"
    "        reason = scrub_audit_text(reason)\n"
    "        error = scrub_audit_text(error)\n")

# assinatura da ancora externa em dominio proprio (nao derivavel da tabela worker_audit_anchors)
sub('''    def _persist_external_anchor(''', '''    def _external_anchor_signature(self, seq_num: int, chain_hash: str, created_at: str) -> str:
        """P-W94: assinatura do arquivo externo em dominio separado da tabela worker_audit_anchors."""
        payload = f"EXTERNAL_ANCHOR_V1:{seq_num}:{chain_hash}:{created_at}"
        return hmac.new(self.supervisor_secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()

    def _legacy_anchor_signature(self, seq_num: Any, chain_hash: str, created_at: str) -> str:
        payload = f"ANCHOR:{seq_num}:{chain_hash}:{created_at}"
        return hmac.new(self.supervisor_secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()

    def _persist_external_anchor(''')
sub('            anchor_payload_line = f"ANCHOR_V1|{seq_num}|{chain_hash}|{created_at}|{anchor_sig}\\n"\n',
    '            ext_sig = self._external_anchor_signature(seq_num, chain_hash, created_at)\n'
    '            anchor_payload_line = f"ANCHOR_V1|{seq_num}|{chain_hash}|{created_at}|{ext_sig}\\n"\n')

sub('''                        expected_ext_payload = f"ANCHOR:{ext_seq}:{ext_hash}:{ext_time}"
                        expected_ext_sig = hmac.new(self.supervisor_secret, expected_ext_payload.encode("ascii"), hashlib.sha256).hexdigest()
                        if not hmac.compare_digest(ext_sig, expected_ext_sig):
                            errors.append(f"Assinatura HMAC invalida no arquivo desacoplado de ancoragem ({self.anchor_file_path.name})")
''', '''                        expected_ext_sig = self._external_anchor_signature(ext_seq, ext_hash, ext_time)
                        if not hmac.compare_digest(ext_sig, expected_ext_sig):
                            if hmac.compare_digest(ext_sig, self._legacy_anchor_signature(ext_seq, ext_hash, ext_time)):
                                errors.append(
                                    f"Ancora desacoplada ({self.anchor_file_path.name}) em formato legado: assinatura identica a da tabela "
                                    "worker_audit_anchors, portanto derivavel dela; nao e prova independente de truncamento. "
                                    "Confirme o log e rode reconcile_anchor() para migrar"
                                )
                            else:
                                errors.append(f"Assinatura HMAC invalida no arquivo desacoplado de ancoragem ({self.anchor_file_path.name})")
''')

i = s.index("    def reconcile_anchor(self) -> bool:")
NEW_REC = '''    def reconcile_anchor(self) -> bool:
        """Reconcile external anchor file from verified SQLite anchor record if desynchronized after unexpected shutdown.

        P-W94: nunca regride uma ancora externa autentica que esteja a frente (ou divirja) da tabela SQLite,
        pois isso e a prova de truncamento; e toda reconstrucao que nao seja de uma ancora ja sincronizada
        deixa um evento assinado 'anchor_reconciled' na trilha.
        """
        if not self.anchor_file_path or not hasattr(self.store, "db") or not self.store.db:
            return False
        estado = None
        seq_num = None
        with self._lock:
            with self._acquire_audit_lock():
                try:
                    row = self.store.db.execute("""
                        SELECT last_sequence_number, last_chain_hash, anchor_signature, anchored_at
                        FROM worker_audit_anchors
                        ORDER BY id DESC LIMIT 1
                    """).fetchone()
                    if not row:
                        return False
                    seq_num, chain_hash, sig, created_at = row
                    # Verify that SQLite anchor record is authentic before rewriting external anchor
                    if not hmac.compare_digest(sig, self._legacy_anchor_signature(seq_num, chain_hash, created_at)):
                        return False
                    estado = "ausente"
                    if self.anchor_file_path.is_file():
                        estado = "invalida"
                        try:
                            parts = self.anchor_file_path.read_text(encoding="utf-8").strip().split("|")
                        except Exception:
                            parts = []
                        if len(parts) == 5 and parts[0] == "ANCHOR_V1" and parts[1].isdigit():
                            e_seq, e_hash, e_time, e_sig = int(parts[1]), parts[2], parts[3], parts[4]
                            nova = hmac.compare_digest(e_sig, self._external_anchor_signature(e_seq, e_hash, e_time))
                            legada = hmac.compare_digest(e_sig, self._legacy_anchor_signature(e_seq, e_hash, e_time))
                            if nova or legada:
                                if e_seq > seq_num or (e_seq == seq_num and e_hash != chain_hash):
                                    # Prova de truncamento ou divergencia: preservar e recusar.
                                    return False
                                if e_seq < seq_num:
                                    estado = "defasada"
                                elif legada and not nova:
                                    estado = "legada"
                                else:
                                    estado = "sincronizada"
                    if not self._persist_external_anchor(seq_num, chain_hash, created_at, sig, force=True):
                        return False
                except Exception:
                    return False
        if estado != "sincronizada":
            try:
                self.record_event(
                    event_type="anchor_reconciled",
                    task_id="__worker_audit__",
                    run_id="__worker_audit__",
                    reason=f"Ancora externa reconstruida a partir da tabela SQLite (estado anterior: {estado})",
                    details={"estado_anterior": estado, "seq_ancora_sqlite": int(seq_num)},
                )
            except Exception:
                return False
        return True
'''
s = s[:i] + NEW_REC
p.write_text(s, encoding="utf-8")
print("P-W94 aplicado em", p)
