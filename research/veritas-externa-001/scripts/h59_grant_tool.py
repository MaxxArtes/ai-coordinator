"""DUET-059 · ferramenta do lado humano (roda no dispositivo do humano, nunca no diretorio do coordenador).
  keygen  PRIV_PEM            -> cria a chave privada (0600) e imprime a chave publica em base64 para auth/human_ed25519.pub
  issue   PRIV_PEM OWNER OPS PROJECTS HORAS OUT.json   (OPS e PROJECTS separados por virgula; '*' = todos os projetos)
  revoke  PRIV_PEM GRANT_ID   -> imprime uma linha para auth/human_revocations.jsonl
"""
import base64, json, os, secrets, sys, time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as S
def canon(b): return json.dumps(b, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
def load(p): return S.load_pem_private_key(open(p, "rb").read(), None)
def sign(k, b): return {"body": b, "sig": base64.b64encode(k.sign(canon(b))).decode()}
cmd = sys.argv[1]
if cmd == "keygen":
    k = Ed25519PrivateKey.generate(); fd = os.open(sys.argv[2], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(fd, k.private_bytes(S.Encoding.PEM, S.PrivateFormat.PKCS8, S.NoEncryption())); os.close(fd)
    print(base64.b64encode(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode())
elif cmd == "issue":
    k = load(sys.argv[2]); t = time.time(); hours = float(sys.argv[6])
    if hours <= 0 or hours > 31 * 24: sys.exit("periodo entre 0 e 744 horas")
    b = {"kind": "human_grant", "v": 1, "grant_id": "g-" + secrets.token_hex(8), "owner": sys.argv[3],
         "ops": [o for o in sys.argv[4].split(",") if o], "projects": [p for p in sys.argv[5].split(",") if p],
         "not_before": t - 5, "expires": t + hours * 3600}
    fd = os.open(sys.argv[7], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600); os.write(fd, json.dumps(sign(k, b)).encode()); os.close(fd)
    print(b["grant_id"])
elif cmd == "revoke":
    print(json.dumps(sign(load(sys.argv[2]), {"kind": "human_revoke", "grant_id": sys.argv[3]})))
else:
    sys.exit(__doc__)
