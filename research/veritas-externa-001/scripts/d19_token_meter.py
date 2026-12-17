"""DUET-019: infraestrutura de medição de tokens SEM inferência nova.
token_meter: normaliza o uso relatado por cada cliente em um esquema único e separa
  bytes (medido), estimado (chars/4, rotulado como estimativa) e relatado pelo provedor.
Compara com a contabilidade atual (runtime.usage + aggregate_usage + trajectory) usando
fixtures sintéticas no FORMATO documentado de cada CLI (números inventados para teste de formato,
não são medições). Uso: PYTHONPATH=<arvore>/src python3 -P d19_token_meter.py
"""
from __future__ import annotations
import json, sys
from dataclasses import dataclass, asdict, field
from typing import Optional

SCHEMA = ("input_uncached", "cache_write", "cache_read", "output", "reasoning")


@dataclass
class Meter:
    client: str
    source: str = "unavailable"        # reported | estimated | unavailable
    input_uncached: Optional[int] = None
    cache_write: Optional[int] = None
    cache_read: Optional[int] = None
    output: Optional[int] = None
    reasoning: Optional[int] = None
    cost_usd: Optional[float] = None
    bytes_in: int = 0
    bytes_out: int = 0
    est_in: int = 0
    est_out: int = 0
    notes: list = field(default_factory=list)

    @property
    def processed_input(self):
        """Tokens de contexto efetivamente processados (sem e com cache)."""
        parts = [self.input_uncached, self.cache_write, self.cache_read]
        return None if all(p is None for p in parts) else sum(p or 0 for p in parts)

    @property
    def reused_context(self):
        return self.cache_read

    def row(self):
        d = asdict(self); d["processed_input"] = self.processed_input; return d


def meter(client: str, prompt: str, stdout: str, final_text: str = "") -> Meter:
    m = Meter(client, bytes_in=len(prompt.encode()), bytes_out=len((final_text or stdout).encode()))
    m.est_in, m.est_out = len(prompt) // 4, len(final_text or stdout) // 4
    objs = []
    for line in stdout.splitlines():
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if isinstance(o, dict):
            objs.append(o)
    if client == "claude":
        # --output-format json: um objeto 'result' com uso cumulativo; stream-json: mensagens + result
        res = [o for o in objs if o.get("type") == "result" and isinstance(o.get("usage"), dict)]
        msgs = [o["message"]["usage"] for o in objs if o.get("type") == "assistant"
                and isinstance(o.get("message"), dict) and isinstance(o["message"].get("usage"), dict)]
        if res:
            u = res[-1]["usage"]; m.source = "reported"
            m.cost_usd = res[-1].get("total_cost_usd")
        elif msgs:
            u = {k: sum(x.get(k, 0) or 0 for x in msgs) for k in
                 ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
            m.source = "reported"; m.notes.append("sem objeto result: soma das mensagens (execução interrompida)")
        else:
            u = None
        if u:
            m.input_uncached = u.get("input_tokens"); m.cache_write = u.get("cache_creation_input_tokens")
            m.cache_read = u.get("cache_read_input_tokens"); m.output = u.get("output_tokens")
    elif client == "codex":
        ev = [o for o in objs if o.get("type") == "turn.completed" and isinstance(o.get("usage"), dict)]
        if ev:
            m.source = "reported"
            tot_in = sum(e["usage"].get("input_tokens", 0) for e in ev)
            cached = sum(e["usage"].get("cached_input_tokens", 0) for e in ev)
            m.input_uncached, m.cache_read = tot_in - cached, cached  # OpenAI: input inclui cache
            m.output = sum(e["usage"].get("output_tokens", 0) for e in ev)
            m.reasoning = sum(e["usage"].get("reasoning_output_tokens", 0) for e in ev) or None
        else:
            m.notes.append("codex sem --json: nenhum uso disponível")
    elif client == "opencode":
        st = [o.get("part") or {} for o in objs if o.get("type") == "step_finish"]
        if st:
            m.source = "reported"
            tk = [p.get("tokens") or {} for p in st]
            m.input_uncached = sum(t.get("input", 0) for t in tk)
            m.output = sum(t.get("output", 0) for t in tk)
            m.reasoning = sum(t.get("reasoning", 0) for t in tk) or None
            m.cache_read = sum((t.get("cache") or {}).get("read", 0) for t in tk)
            m.cache_write = sum((t.get("cache") or {}).get("write", 0) for t in tk)
            m.cost_usd = sum(p.get("cost", 0) for p in st)
    if m.source == "unavailable":
        m.source = "estimated"; m.notes.append("sem uso relatado: só bytes e estimativa chars/4")
    return m


# ------------------------------------------------------------ fixtures de formato (sintéticas)
def claude_loop(turns=20, sys_ctx=6000, step=900, out=250):
    """Loop de agente com cache: cada turno relê o contexto anterior pelo cache."""
    msgs, cread, cwrite, inp, outp = [], 0, 0, 0, 0
    ctx = sys_ctx
    for t in range(turns):
        u = {"input_tokens": 40, "cache_creation_input_tokens": step if t else sys_ctx,
             "cache_read_input_tokens": ctx - step if t else 0, "output_tokens": out}
        msgs.append(json.dumps({"type": "assistant", "message": {"usage": u}}))
        cread += u["cache_read_input_tokens"]; cwrite += u["cache_creation_input_tokens"]; inp += 40; outp += out
        ctx += step + out
    result = {"type": "result", "total_cost_usd": 0.0, "usage": {"input_tokens": inp, "cache_creation_input_tokens": cwrite,
              "cache_read_input_tokens": cread, "output_tokens": outp}}
    return msgs, json.dumps(result)


def current_accounting(client, stdout):
    """Como a base mede hoje: runtime.usage + aggregate_usage + regra do trajectory."""
    from ai_coordinator import runtime
    u = runtime.usage(client, stdout)
    agg = runtime.aggregate_usage([{"usage": u}])
    if "total_tokens" in u: tok = u["total_tokens"]
    elif "output_tokens" in u or "input_tokens" in u: tok = int(u.get("input_tokens", 0)) + int(u.get("output_tokens", 0))
    else: tok = None
    return dict(raw=u, accounting_status=agg["accounting_status"], trajectory_tokens=tok)


def main():
    out = {}
    msgs, result = claude_loop()
    prompt = "x" * 24000
    cases = {
        "claude_json_result": ("claude", result),
        "claude_stream_interrupted": ("claude", "\n".join(msgs[:12])),
        "claude_stream_full": ("claude", "\n".join(msgs + [result])),
        "codex_no_json(current launcher)": ("codex", "texto final sem eventos"),
        "codex_json": ("codex", "\n".join(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 9000 + 1500 * i,
                         "cached_input_tokens": 7000 + 1500 * i, "output_tokens": 300}}) for i in range(5))),
        "opencode_steps": ("opencode", "\n".join(json.dumps({"type": "step_finish", "part": {"tokens": {"total": 5000,
                         "input": 600, "output": 200, "reasoning": 0, "cache": {"read": 4000, "write": 200}}, "cost": 0.0,
                         "reason": "stop"}}) for _ in range(4))),
    }
    for name, (client, stdout) in cases.items():
        m = meter(client, prompt, stdout, final_text="y" * 2000)
        cur = current_accounting(client, stdout)
        pi = m.processed_input
        tt = cur["trajectory_tokens"]
        out[name] = dict(meter=m.row(), current=cur,
                         current_vs_processed_pct=(round(100 * tt / (pi + (m.output or 0)), 1) if (tt and pi) else None))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
