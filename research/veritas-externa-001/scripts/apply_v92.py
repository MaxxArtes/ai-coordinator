#!/usr/bin/env python3
"""P-V92: verificador do baseline. Uso: apply_v92.py <arvore>
1) não procura mais a chave na pasta atual; 2) só chama de 'Oficial' a chave cujo módulo confere com o SHA-256 fixado;
3) recusa expoente diferente de 65537 e módulo menor que 2048 bits; 4) compara a fingerprint do relatório com a da chave;
5) --require-signature: sem assinatura válida da chave oficial, reprova (código 1); 6) alerta quando o relatório vem sem assinatura
e a chave oficial está disponível. Também acrescenta --require-signature ao comando de auditoria da documentação."""
import sys, os
T = sys.argv[1]
OFF = "OFFICIAL_SHA"

def sub(txt, old, new, n=1):
    assert txt.count(old) == n, (old[:60], txt.count(old)); return txt.replace(old, new)

p = os.path.join(T, "scripts", "verify_baseline_integrity.py"); s = open(p, encoding="utf-8").read()
s = sub(s, 'SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")\n',
 'SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")\n\n'
 '# P-V92: SHA-256 dos 256 bytes do módulo da chave oficial da autoridade (keys/baseline_authority_pubkey.json).\n'
 '# Só a chave com este módulo é chamada de "Oficial"; qualquer outra é "fornecida".\n'
 'OFFICIAL_MODULUS_SHA256 = "' + OFF + '"\n\n\n'
 'def modulus_sha256(public_key_data: Optional[Dict[str, Any]]) -> Optional[str]:\n'
 '    """P-V92: SHA-256 do módulo (256 bytes, big-endian), calculado e não lido do arquivo."""\n'
 '    try:\n'
 '        n = int(str((public_key_data or {}).get("modulus", "")), 16)\n'
 '        return hashlib.sha256(n.to_bytes(256, "big")).hexdigest()\n'
 '    except (ValueError, OverflowError):\n'
 '        return None\n')
s = sub(s, '''    if digital_sig and public_key_data:
        modulus = public_key_data.get("modulus", "")
        pub_exp = public_key_data.get("public_exponent", 65537)
        sig_valid = rsa_verify_standalone(root_bytes, digital_sig, modulus, pub_exp)
''', '''    key_hash = modulus_sha256(public_key_data) if public_key_data else None
    audit_meta["key_modulus_sha256"] = key_hash
    audit_meta["key_is_official"] = bool(key_hash) and hmac.compare_digest(key_hash, OFFICIAL_MODULUS_SHA256)
    if public_key_data:
        # P-V92: expoente fixo e tamanho do módulo; expoente 1 aceitaria "assinatura" sem chave privada
        if public_key_data.get("public_exponent") != 65537:
            issues.append("chave pública com expoente diferente de 65537: recusada.")
        try:
            # a chave oficial tem 2047 bits (o primeiro nibble do módulo é 7); aceita 2041 a 2048
            if not 2041 <= int(str(public_key_data.get("modulus", "")), 16).bit_length() <= 2048:
                issues.append("chave pública com módulo fora de 2041 a 2048 bits: recusada.")
        except ValueError:
            issues.append("chave pública com módulo ilegível: recusada.")
        rep_fp = report_data.get("public_key_fingerprint")
        key_fp = public_key_data.get("fingerprint_sha256")
        if digital_sig and rep_fp and key_fp and not hmac.compare_digest(str(rep_fp), str(key_fp)):
            issues.append("public_key_fingerprint do relatório não confere com a fingerprint da chave usada.")
    if digital_sig and public_key_data:
        modulus = public_key_data.get("modulus", "")
        pub_exp = public_key_data.get("public_exponent", 65537)
        sig_valid = rsa_verify_standalone(root_bytes, digital_sig, modulus, pub_exp) if pub_exp == 65537 else False
''')
s = sub(s, '''    script_dir = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(script_dir, "..", "keys", "baseline_authority_pubkey.json"))
    candidates.append(os.path.join(os.getcwd(), "keys", "baseline_authority_pubkey.json"))
''', '''    script_dir = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(script_dir, "..", "keys", "baseline_authority_pubkey.json"))
    # P-V92: a pasta atual não é mais consultada (quem controla a pasta escolheria a chave)
''')
s = sub(s, '''    parser.add_argument("--cross-check", action="store_true",''',
'''    parser.add_argument("--require-signature", action="store_true", help="Reprova (código 1) se o relatório não tiver assinatura digital válida da chave oficial da autoridade")
    parser.add_argument("--cross-check", action="store_true",''')
s = sub(s, '''    valid, issues, audit_meta = verify_standalone_baseline(raw_data, hmac_key, pubkey_data)
''', '''    valid, issues, audit_meta = verify_standalone_baseline(raw_data, hmac_key, pubkey_data)
    if args.require_signature and not (audit_meta.get("digital_signature_valid") is True and audit_meta.get("key_is_official")):
        issues.append("--require-signature: o relatório não tem assinatura digital válida da chave oficial da autoridade.")
        valid = False
''')
s = sub(s, '''        print(f"  Autoridade:       {pubkey_data.get('authority', 'Desconhecida')} (Key ID: {pubkey_data.get('key_id')})")
        print(f"  Fingerprint:      {pubkey_data.get('fingerprint_sha256', '')[:16]}...")
''', '''        print(f"  Autoridade:       {pubkey_data.get('authority', 'Desconhecida')} (Key ID: {pubkey_data.get('key_id')})")
        print(f"  Fingerprint:      {pubkey_data.get('fingerprint_sha256', '')[:16]}... (declarada no arquivo)")
        print(f"  SHA-256 módulo:   {(modulus_sha256(pubkey_data) or 'ilegível')[:16]}... (calculado)")
''')
s = sub(s, '''        if dig_val is True:
            print(f"  [3a/4] Assinatura Digital Pública:     [OK] AUTÊNTICA (Comprovada por Chave Pública Oficial)")
''', '''        if dig_val is True and audit_meta.get("key_is_official"):
            print(f"  [3a/4] Assinatura Digital Pública:     [OK] AUTÊNTICA (Comprovada por Chave Pública Oficial)")
        elif dig_val is True:
            print(f"  [3a/4] Assinatura Digital Pública:     [OK] confere com a chave fornecida, que NÃO é a chave oficial da autoridade")
''')
s = sub(s, '''    else:
        print(f"  [3a/4] Assinatura Digital Pública:     [IGNORADO - Modo sem assinatura digital]")
''', '''    else:
        print(f"  [3a/4] Assinatura Digital Pública:     [IGNORADO - Modo sem assinatura digital]")
        if pubkey_data and modulus_sha256(pubkey_data) == OFFICIAL_MODULUS_SHA256:
            print(f"  [ALERTA] Relatório sem assinatura digital, com a chave oficial disponível: não é prova de autoria. Use --require-signature.")
''')
s = sub(s, '''        if has_dig_sig:
            print(f"\\n>>> SUCESSO: Integridade estrutural e autenticidade pública comprovadas criptograficamente.")''',
'''        if has_dig_sig and not audit_meta.get("key_is_official"):
            print(f"\\n>>> SUCESSO PARCIAL: assinatura confere com uma chave que NÃO é a oficial; autoria da autoridade NÃO comprovada.")
            print(f"    SHA-256 do módulo da chave usada: {audit_meta.get('key_modulus_sha256')}")
        elif has_dig_sig:
            print(f"\\n>>> SUCESSO: Integridade estrutural e autenticidade pública comprovadas criptograficamente.")''')
import json, hashlib
k = json.load(open(os.path.join(T, "keys", "baseline_authority_pubkey.json")))
s = s.replace(OFF, hashlib.sha256(int(k["modulus"], 16).to_bytes(256, "big")).hexdigest())
open(p, "w", encoding="utf-8").write(s)
for rel in ("docs/benchmarks/baseline_v0.5.1_report.md", "scripts/generate_baseline_report_md.py"):
    q = os.path.join(T, rel); t = open(q, encoding="utf-8").read()
    t = sub(t, "python scripts/verify_baseline_integrity.py --report docs/benchmarks/baseline_reference_run.json\n",
              "python scripts/verify_baseline_integrity.py --report docs/benchmarks/baseline_reference_run.json --require-signature\n")
    open(q, "w", encoding="utf-8").write(t)
print("ok", T)
