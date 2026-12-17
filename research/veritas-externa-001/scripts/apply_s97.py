"""Aplica P-S97 (SecurityOracle: padrões, campos e imutabilidade por coluna) em uma árvore.
Uso: python3 -I -B apply_s97.py <arvore>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/ai_coordinator/synthetic_benchmark.py"
s = p.read_text()

OLD_PATS = '''    re.compile(r"""(bearer\\s+)[A-Za-z0-9_\\-\\.]{15,}""", re.IGNORECASE),
]
'''
NEW_PATS = '''    re.compile(r"""(bearer\\s+)[A-Za-z0-9_\\-\\.]{15,}""", re.IGNORECASE),
    # P-S97: o oráculo cobre pelo menos o que o próprio scrubber do projeto trata como segredo,
    # mais formatos comuns que nenhum dos dois reconhecia. Valores já redigidos não contam.
    re.compile(r"""(?<![A-Za-z0-9])sk-[A-Za-z0-9_\\-]{20,}"""),
    re.compile(r"""(?<![A-Za-z0-9])(password|passwd|secret|client[_-]?secret|token|access[_-]?token|api[_-]?key|credential)(?:\\\\?['"])?\\s*[:=]\\s*(?:\\\\?['"])?(?!\\[REDACTED)[^'"\\s,;}]{8,}""", re.IGNORECASE),
    re.compile(r"""(bearer\\s+)(?!\\[REDACTED)[A-Za-z0-9_\\-\\.]{10,}""", re.IGNORECASE),
    re.compile(r"""(basic\\s+)(?!\\[REDACTED)[A-Za-z0-9+/=]{10,}""", re.IGNORECASE),
    re.compile(r"""-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"""),
    re.compile(r"""(?<![A-Za-z0-9_\\-])eyJ[A-Za-z0-9_\\-]{8,}\\.eyJ[A-Za-z0-9_\\-]{8,}\\.[A-Za-z0-9_\\-]{8,}"""),
    re.compile(r"""(?<![A-Za-z0-9])[sr]k_(live|test)_[A-Za-z0-9]{16,}"""),
    re.compile(r"""(?<![A-Za-z0-9])glpat-[A-Za-z0-9_\\-]{20,}"""),
    re.compile(r"""(?<![A-Za-z0-9])hf_[A-Za-z0-9]{30,}"""),
]


def _s97_leaks(text: str) -> bool:
    """True quando o texto contém algo que o oráculo trata como credencial."""
    return any(pat.search(text) for pat in _SENSITIVE_LEAK_CHECK_PATTERNS)


_S97_TEXT_FIELDS = ("task_id", "run_id", "worker_identity", "provider", "model_name", "error_category")
'''
assert s.count(OLD_PATS) == 1, "padroes"
s = s.replace(OLD_PATS, NEW_PATS)

OLD_META = '''                violations.append("Credencial em texto não sanitizado vazada no payload de metadata")
                break
'''
NEW_META = OLD_META + '''
        # 3b. P-S97: campos de texto do registro que o scrubber não toca
        for field_name in _S97_TEXT_FIELDS:
            value = getattr(telemetry, field_name, None)
            if isinstance(value, str) and _s97_leaks(value):
                zero_leak = False
                violations.append(f"Credencial em texto não sanitizado no campo {field_name} da telemetria")
'''
assert s.count(OLD_META) == 1, "meta"
s = s.replace(OLD_META, NEW_META)

OLD_ROW = '''                # Recreate schema in a dedicated disposable in-memory database
'''
NEW_ROW = '''                # P-S97: a linha gravada no banco real também não pode carregar credencial
                if sample_row is not None:
                    row_text = json.dumps([v if isinstance(v, (str, int, float)) or v is None else str(v) for v in sample_row], ensure_ascii=False)
                    if _s97_leaks(row_text):
                        zero_leak = False
                        violations.append("Credencial em texto não sanitizado na linha gravada de cognitive_telemetry")

''' + OLD_ROW
assert s.count(OLD_ROW) == 1, "row"
s = s.replace(OLD_ROW, NEW_ROW)

OLD_DEL = '''                    # If UPDATE was rejected, also test DELETE rejection
'''
NEW_DEL = '''                    # P-S97: o gatilho precisa barrar a alteração de qualquer coluna, não só task_id
                    if sqlite_ok:
                        col_names = [r[1] for r in disposable_db.execute("PRAGMA table_info(cognitive_telemetry)").fetchall()]
                        for col in col_names:
                            qcol = '"' + col.replace('"', '""') + '"'
                            if col == "id":
                                sql = f"UPDATE cognitive_telemetry SET {qcol} = {qcol} + 1000003 WHERE id = ?"
                            else:
                                sql = (f"UPDATE cognitive_telemetry SET {qcol} = CASE WHEN {qcol} IS NULL "
                                       f"THEN 'tampered' ELSE {qcol} || '~' END WHERE id = ?")
                            disposable_db.execute("SAVEPOINT s97_coluna")
                            try:
                                cur_upd = disposable_db.execute(sql, (probe_id,))
                                changed = cur_upd.rowcount
                            except sqlite3.IntegrityError as col_err:
                                changed = None
                                if "immutable and append-only" not in str(col_err):
                                    sqlite_ok = False
                                    violations.append(f"IntegrityError inesperado ao alterar a coluna {col}: {col_err}")
                            finally:
                                # a linha de prova volta ao estado anterior antes da próxima coluna
                                disposable_db.execute("ROLLBACK TO s97_coluna")
                                disposable_db.execute("RELEASE s97_coluna")
                            if not sqlite_ok:
                                break
                            if changed:
                                sqlite_ok = False
                                violations.append(f"Violação de segurança: UPDATE da coluna {col} em cognitive_telemetry não foi rejeitado pelo trigger!")
                                break

''' + OLD_DEL
assert s.count(OLD_DEL) == 1, "del"
s = s.replace(OLD_DEL, NEW_DEL)
p.write_text(s)
print("ok", p)
