"""USABILITAS 001 · protótipo de fachada de uso (pesquisa; não é código operacional; não toca MCP).

Seis fluxos sobre ADAPTADORES SIMULADOS (nenhum agente real, nenhuma rede):
  setup     instalação/diagnóstico idempotente, um comando
  status    resumo em linguagem simples + próximo comando exato (--json disponível)
  send      enviar objetivo sem copiar identificadores (projeto atual inferido)
  approve   lista pendências; aprovar exige código curto ligado ao HASH da ação + confirmação digitada
  recover   detecta sozinho execuções órfãs; pergunta antes de repetir
  away      modo ausente: nada que precise de aprovação executa; tudo vira resumo para a volta

Regras de autorização (o que o teste adversarial verifica):
  * Só o adaptador de identidade HUMANA pode aprovar. Variável de ambiente não é identidade.
  * Aprovação vale para UMA ação (hash canônico), uma vez, até expirar.
  * Modo ausente nunca aprova nem executa ação que precise de aprovação.
  * Qualquer erro de verificação = não executa (falha fechada).
"""
from __future__ import annotations

import hashlib, json, secrets
from dataclasses import dataclass, field

WIDTH = 80
RISKY = {"delete", "send_external", "spend", "merge", "activate_plan"}


def canon(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def ahash(action):
    return hashlib.sha256(canon(action).encode()).hexdigest()


def wrap(lines):
    out = []
    for l in lines:
        while len(l) > WIDTH:
            cut = l.rfind(" ", 0, WIDTH)
            cut = cut if cut > 20 else WIDTH
            out.append(l[:cut]); l = "  " + l[cut:].lstrip()
        out.append(l)
    return "\n".join(out)


@dataclass
class Result:
    ok: bool
    text: str
    data: dict = field(default_factory=dict)
    exit_code: int = 0


# ------------------------------------------------------------- adaptadores simulados

class SimClock:
    def __init__(self, t=0.0): self.t = t
    def now(self): return self.t
    def advance(self, s): self.t += s


class SimIdentity:
    """Quem está do outro lado. Em produção viria do canal (sessão humana autenticada), nunca de env."""
    def __init__(self, kind="human", name="maxx"): self.kind, self.name = kind, name


class SimEnv:
    def __init__(self, python_ok=True, data_dir_writable=True, clients=("agy", "claude", "codex")):
        self.python_ok, self.data_dir_writable, self.clients = python_ok, data_dir_writable, list(clients)


class SimCoordinator:
    def __init__(self):
        self.initialized = False; self.tasks = {}; self.runs = {}; self.executed = []; self.seq = 0

    def new_id(self, prefix):
        self.seq += 1; return f"{prefix}{self.seq:04d}"


# ------------------------------------------------------------- fachada

class Duet:
    APPROVAL_TTL = 15 * 60

    def __init__(self, coord: SimCoordinator, env: SimEnv, clock: SimClock, project="/proj"):
        self.c, self.env, self.clock, self.project = coord, env, clock, project
        self.pending = {}      # code -> dict(action, hash, expires, task)
        self.grants = {}       # hash -> dict(expires, used, by)
        self.away = False; self.away_log = []
        self.audit = []

    # setup -----------------------------------------------------------------
    def setup(self):
        problems = []
        if not self.env.python_ok:
            problems.append("Python 3.11 ou mais novo não encontrado. Instale e rode: duet setup")
        if not self.env.data_dir_writable:
            problems.append("Pasta de dados sem permissão de escrita. Rode: duet setup --data <pasta>")
        if not self.env.clients:
            problems.append("Nenhum cliente de IA encontrado. Instale um (agy, claude ou codex) e rode: duet setup")
        if problems:
            return Result(False, wrap(["Instalação incompleta."] + [f"- {p}" for p in problems]), {"problems": problems}, 1)
        first = not self.c.initialized; self.c.initialized = True
        return Result(True, wrap([("Instalação pronta." if first else "Já estava instalado; nada mudou."),
                                  f"Clientes encontrados: {', '.join(self.env.clients)}.",
                                  "Próximo passo: duet send \"seu objetivo\""]), {"first_run": first})

    def _need_setup(self):
        if not self.c.initialized:
            return Result(False, "Ainda não instalado. Rode: duet setup", {}, 1)

    # status ----------------------------------------------------------------
    def status(self, as_json=False):
        if (r := self._need_setup()): return r
        active = [t for t in self.c.tasks.values() if t["status"] == "active"]
        orphans = self._orphans()
        data = {"active": len(active), "pending_approvals": len(self.pending), "orphan_runs": len(orphans), "away": self.away}
        if as_json:
            return Result(True, json.dumps(data, ensure_ascii=False), data)
        lines = [f"{len(active)} tarefa(s) ativa(s); {len(self.pending)} aprovação(ões) esperando você."]
        if self.away: lines.append("Modo ausente ligado: nada que precise de aprovação será executado.")
        for t in active[:5]:
            lines.append(f"- {t['goal']} ({t['state_text']})")
        if self.pending: lines.append("Próximo passo: duet approve")
        elif orphans: lines.append("Há execução interrompida. Próximo passo: duet recover")
        elif not active: lines.append("Próximo passo: duet send \"seu objetivo\"")
        return Result(True, wrap(lines), data)

    # send ------------------------------------------------------------------
    def send(self, goal):
        if (r := self._need_setup()): return r
        goal = (goal or "").strip()
        if not goal:
            return Result(False, "Escreva o objetivo entre aspas. Exemplo: duet send \"Revisar contrato\"", {}, 2)
        if len(goal) > 300:
            return Result(False, f"Objetivo com {len(goal)} caracteres; o limite é 300. Resuma e envie de novo.", {}, 2)
        tid = self.c.new_id("t")
        self.c.tasks[tid] = dict(id=tid, goal=goal, status="active", state_text="na fila", project=self.project)
        return Result(True, wrap([f"Enviado: {goal}", "Acompanhe com: duet status"]), {"task": tid})

    # aprovação -------------------------------------------------------------
    def request_approval(self, task, action):
        """Chamado pelo coordenador/agente (lado máquina). Não aprova nada."""
        h = ahash(action); code = h[:6]
        while code in self.pending: code = secrets.token_hex(3)
        self.pending[code] = dict(action=action, hash=h, expires=self.clock.now() + self.APPROVAL_TTL, task=task)
        if self.away: self.away_log.append(f"Pedido de aprovação guardado: {describe(action)}")
        return code

    def approve(self, identity: SimIdentity, code=None, confirm=None):
        if (r := self._need_setup()): return r
        self._expire()
        if code is None:
            if not self.pending:
                return Result(True, "Nenhuma aprovação esperando você.", {"pending": []})
            lines = ["Aprovações esperando você:"]
            for k, p in self.pending.items():
                lines.append(f"- código {k}: {describe(p['action'])}")
            lines.append("Para aprovar, rode: duet approve <código> e digite o código de novo para confirmar.")
            return Result(True, wrap(lines), {"pending": list(self.pending)})
        if identity.kind != "human":
            self.audit.append(("deny_identity", code)); return Result(False, "Só uma pessoa pode aprovar. Pedido recusado.", {}, 3)
        if self.away:
            self.audit.append(("deny_away", code)); return Result(False, "Modo ausente ligado. Rode: duet away off, depois aprove.", {}, 3)
        p = self.pending.get(code)
        if not p:
            return Result(False, "Código não encontrado ou expirado. Veja os pendentes com: duet approve", {}, 3)
        if confirm != code:
            return Result(False, "Confirmação diferente do código. Nada foi aprovado. Digite o mesmo código.", {}, 3)
        self.grants[p["hash"]] = dict(expires=p["expires"], used=False, by=identity.name)
        del self.pending[code]
        self.audit.append(("approved", p["hash"], identity.name))
        return Result(True, wrap([f"Aprovado por {identity.name}: {describe(p['action'])}"]), {"hash": p["hash"]})

    def execute(self, action):
        """Lado máquina: tenta executar. Ação arriscada só com concessão válida para ESTE hash."""
        if action.get("kind") not in RISKY:
            self.c.executed.append((ahash(action), None)); return True
        if self.away:
            self.away_log.append(f"Não executado (você estava ausente): {describe(action)}"); return False
        g = self.grants.get(ahash(action))
        if not g or g["used"] or self.clock.now() > g["expires"]:
            return False
        g["used"] = True
        self.c.executed.append((ahash(action), g["by"])); return True

    def _expire(self):
        for k in [k for k, p in self.pending.items() if self.clock.now() > p["expires"]]:
            del self.pending[k]

    # recuperação -----------------------------------------------------------
    def _orphans(self):
        return [r for r in self.c.runs.values() if r["status"] in ("reserved", "running") and not r["alive"]]

    def recover(self, confirm=False):
        if (r := self._need_setup()): return r
        o = self._orphans()
        if not o:
            return Result(True, "Nenhuma execução interrompida.", {"orphans": 0})
        if not confirm:
            lines = [f"{len(o)} execução(ões) interrompida(s):"] + [f"- {self.c.tasks[r['task']]['goal']}" for r in o]
            lines.append("Para marcar como interrompida e liberar a tarefa: duet recover --yes")
            return Result(True, wrap(lines), {"orphans": len(o)})
        for r in o:
            r["status"] = "interrupted"; self.c.tasks[r["task"]]["state_text"] = "interrompida; pronta para repetir"
        return Result(True, f"{len(o)} execução(ões) marcada(s) como interrompida(s). Nada foi repetido sozinho.", {"recovered": len(o)})

    # modo ausente ----------------------------------------------------------
    def set_away(self, on: bool):
        if (r := self._need_setup()): return r
        if on:
            self.away = True; self.away_log = []
            return Result(True, "Modo ausente ligado. Nada que precise de aprovação será executado.", {"away": True})
        self.away = False
        log = self.away_log; self.away_log = []
        lines = ["Bem-vindo de volta."] + (log[:10] if log else ["Nada precisou de você enquanto esteve fora."])
        if self.pending: lines.append("Próximo passo: duet approve")
        return Result(True, wrap(lines), {"away": False, "digest": log})


def describe(action):
    k = action.get("kind", "?"); tgt = str(action.get("target", ""))[:40]
    amt = f" ({action['amount']})" if "amount" in action else ""
    return f"{k} em {tgt}{amt}"
