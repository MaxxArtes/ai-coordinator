"""DUET-085: custo de storage.scrub e telemetry.scrub_sensitive_text antes e depois de P-U85 (microssegundos por chamada)."""
import json, random, string, sys, time
from ai_coordinator import storage, telemetry
LABEL = sys.argv[1]
random.seed(85)
palavras = " ".join("".join(random.choice(string.ascii_lowercase) for _ in range(random.randint(3, 9))) for _ in range(1400))
textos = {
    "objetivo_200": "Corrigir o calculo do painel comercial e revisar os testes da opcao 455 antes da entrega de sexta",
    "snapshot_10k_letras": json.dumps({"summary": palavras[:10000], "pending": ["revisar"]}),
    "snapshot_10k_tecnico": json.dumps({"summary": ("token budget api key cookie authorization password reset " * 180)[:10000]}),
}
for nome, t in textos.items():
    for fn_nome, fn in (("storage.scrub", storage.scrub), ("telemetry.text", telemetry.scrub_sensitive_text)):
        n = 300
        fn(t)
        best = None
        for _ in range(5):
            t0 = time.perf_counter()
            for _ in range(n):
                fn(t)
            dt = (time.perf_counter() - t0) / n * 1e6
            best = dt if best is None else min(best, dt)
        print(json.dumps({"arvore": LABEL, "texto": nome, "tamanho": len(t), "limpeza": fn_nome, "us": round(best, 1)}))
