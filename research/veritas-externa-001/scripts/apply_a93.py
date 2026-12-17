"""Aplica P-A93 numa arvore (argumento: raiz). Substituicoes exatas; falha se algum trecho nao for achado."""
import sys, re
root = sys.argv[1]
def sub(path, old, new, count=1):
    p = f"{root}/{path}"; s = open(p, encoding="utf-8").read()
    if s.count(old) != count:
        raise SystemExit(f"trecho nao encontrado ({s.count(old)}x) em {path}: {old[:70]!r}")
    open(p, "w", encoding="utf-8").write(s.replace(old, new))
MA = "src/ai_coordinator/manifest_auth.py"
# 1. identificadores sem espaco nas pontas nem caracteres invisiveis
sub(MA, '''        if not self.execution_scope_id or not isinstance(self.execution_scope_id, str):
            raise CanonicalSerializationError("execution_scope_id must be a non-empty string")
''', '''        if not self.execution_scope_id or not isinstance(self.execution_scope_id, str):
            raise CanonicalSerializationError("execution_scope_id must be a non-empty string")
        # P-A93: a forma canonica remove espacos das pontas; um identificador com espaco ou caractere
        # invisivel teria a mesma assinatura que o original e outra chave de anti-replay.
        for _fname in ("authorization_id", "execution_scope_id"):
            _fval = getattr(self, _fname)
            if _fval != _fval.strip() or any(ch.isspace() or not ch.isprintable() for ch in _fval):
                raise CanonicalSerializationError(
                    f"{_fname} nao pode conter espacos, quebras de linha ou caracteres invisiveis: {_fval!r}"
                )
''')
sub(MA, '''        if not self.authorizer_identity or not isinstance(self.authorizer_identity, str):
            raise CanonicalSerializationError("authorizer_identity must be a non-empty string")
''', '''        if not self.authorizer_identity or not isinstance(self.authorizer_identity, str):
            raise CanonicalSerializationError("authorizer_identity must be a non-empty string")
        if self.authorizer_identity != self.authorizer_identity.strip():
            raise CanonicalSerializationError("authorizer_identity nao pode ter espacos nas pontas (P-A93)")
''')
# 2. verificador: aprovacao fornecida sem autoridade nao conta; modo que exige aprovacao; prazo maximo
sub(MA, '''        check_replay: bool = True,
        human_approval: Optional[HumanOperationalApproval] = None,
        human_authority: Optional[HumanOperationalAuthority] = None,
    ) -> TripartiteVerificationResult:
        """Perform full tripartite verification.
''', '''        check_replay: bool = True,
        human_approval: Optional[HumanOperationalApproval] = None,
        human_authority: Optional[HumanOperationalAuthority] = None,
        require_human_approval: bool = False,
    ) -> TripartiteVerificationResult:
        """Perform full tripartite verification.
''')
sub(MA, '''                elif requested_dispatches > manifest.max_dispatches:''', '''                elif exp_dt <= iss_dt or (exp_dt - iss_dt) > MAX_MANIFEST_LIFETIME:
                    tier3_valid = False
                    tier3_reason = (
                        f"Manifest validity window must be positive and at most {MAX_MANIFEST_LIFETIME.days} days "
                        f"(issued {manifest.issued_at_utc}, valid until {manifest.valid_until_utc})"
                    )
                elif requested_dispatches > manifest.max_dispatches:''')
sub(MA, '''                elif human_approval is not None and resolved_authority is not None:''', '''                elif human_approval is not None and resolved_authority is None:
                    tier3_valid = False
                    tier3_reason = (
                        "Human operational approval was supplied but no HumanOperationalAuthority is available "
                        "to verify it (unverified approval is rejected)"
                    )
                elif human_approval is None and require_human_approval:
                    tier3_valid = False
                    tier3_reason = (
                        "Authenticated human approval (HumanOperationalApproval) is required; "
                        "a boolean consent flag alone is not accepted"
                    )
                elif human_approval is not None and resolved_authority is not None:''')
sub(MA, '''                    tier3_valid = True
                    tier3_reason = "Human operational constraints, commit match, budget, and scope fully verified"
''', '''                    tier3_valid = True
                    tier3_reason = (
                        "Human operational constraints, commit match, budget, and scope fully verified "
                        "(boolean consent only: no authenticated human approval was checked)"
                    )
''')
sub(MA, '''KEY_STATUS_ACTIVE = "active"''', '''# P-A93: prazo maximo entre emissao e validade de um manifesto de autorizacao
MAX_MANIFEST_LIFETIME = dt.timedelta(days=30)

KEY_STATUS_ACTIVE = "active"''')
# verify_or_raise repassa o novo parametro
sub(MA, '''        human_approval: Optional[HumanOperationalApproval] = None,
        human_authority: Optional[HumanOperationalAuthority] = None,
    ) -> TripartiteVerificationResult:
        """Perform full tripartite verification and raise specific exception on failure."""
        result = self.verify(''', '''        human_approval: Optional[HumanOperationalApproval] = None,
        human_authority: Optional[HumanOperationalAuthority] = None,
        require_human_approval: bool = False,
    ) -> TripartiteVerificationResult:
        """Perform full tripartite verification and raise specific exception on failure."""
        result = self.verify(''')
sub(MA, '''            human_approval=human_approval,
            human_authority=human_authority,
        )

        if not result.tier1_crypto_valid:''', '''            human_approval=human_approval,
            human_authority=human_authority,
            require_human_approval=require_human_approval,
        )

        if not result.tier1_crypto_valid:''')
# 3. atomic_quota exige aprovacao autenticada no verificador tambem (defesa em profundidade)
sub("src/ai_coordinator/openrouter/atomic_quota.py", '''            human_approval=resolved_approval,
            human_authority=self.human_authority,
        )''', '''            human_approval=resolved_approval,
            human_authority=self.human_authority,
            require_human_approval=True,
        )''')
# 4. piloto: sem autoconfianca na chave do proprio manifesto; legado marcado e recusavel
PP = "scripts/prepare_pilot_text_call.py"
sub(PP, '''def validate_authorization_manifest(
    manifest_data: Dict[str, Any],
    expected_model: str,
    expected_commit: str,
) -> Tuple[bool, str]:''', '''def validate_authorization_manifest(
    manifest_data: Dict[str, Any],
    expected_model: str,
    expected_commit: str,
    allow_unsigned_legacy: bool = True,
) -> Tuple[bool, str]:''')
s = open(f"{root}/{PP}", encoding="utf-8").read()
i0 = s.index("            if os.path.exists(default_ts_path):\n                trust_store = TrustStore.load_from_file(default_ts_path)\n            else:\n")
i1 = s.index("            verifier = TripartiteAuthorizationVerifier(trust_store=trust_store)", i0)
s = s[:i0] + '''            if not os.path.exists(default_ts_path):
                # P-A93: sem trust store nao ha autoridade de chave; confiar na chave que o proprio
                # manifesto traz deixaria qualquer um assinar a propria autorizacao.
                return False, f"Trust store ausente ({default_ts_path}): manifesto assinado nao pode ser verificado"
            trust_store = TrustStore.load_from_file(default_ts_path)

''' + s[i1:]
open(f"{root}/{PP}", "w", encoding="utf-8").write(s)
sub(PP, '''    # Legacy Phase 4C.1: Unsigned dictionary manifest validation
    required = ["target_model", "max_budget_usd", "code_commit", "authorizer", "valid_until"]''', '''    # Legacy Phase 4C.1: Unsigned dictionary manifest validation
    if not allow_unsigned_legacy:
        return False, "Manifesto legado NÃO assinado recusado (--require-signed-manifest): use o formato assinado Ed25519"
    required = ["target_model", "max_budget_usd", "code_commit", "authorizer", "valid_until"]''')
sub(PP, '''    return True, f"Manifesto formal comprovado (autorizador: '{authorizer}', commit: {code_commit[:8]})"''',
    '''    return True, (
        f"Manifesto formal comprovado apenas no formato legado NÃO assinado (sem prova criptográfica; "
        f"autorizador declarado: '{authorizer}', commit: {code_commit[:8]})"
    )''')
sub(PP, '''    parser.add_argument("--authorization-manifest", type=str, default=None, help="Caminho para manifesto JSON de autorização formal")''',
    '''    parser.add_argument("--authorization-manifest", type=str, default=None, help="Caminho para manifesto JSON de autorização formal")
    parser.add_argument("--require-signed-manifest", action="store_true", default=False, help="Recusar manifesto legado sem assinatura Ed25519")''')
sub(PP, '''                    manifest_validation_result = validate_authorization_manifest(
                        m_data,
                        expected_model=args.model_id or m_data.get("target_model", ""),
                        expected_commit=commit_hash,
                    )''', '''                    manifest_validation_result = validate_authorization_manifest(
                        m_data,
                        expected_model=args.model_id or m_data.get("target_model", ""),
                        expected_commit=commit_hash,
                        allow_unsigned_legacy=not args.require_signed_manifest,
                    )''')
print("ok", root)
