"""P1 (physical, Linux): does local CPU contention follow slowdown = max(1, load/cap)?
Runs k concurrent single-CPU burners (k = 1..8) and the slot mixes used by the dispatcher
(3 local slots; big task = 2 burners). Records wall time per burner. 3 repetitions."""
import json, os, subprocess, sys, time, statistics
HERE = os.path.dirname(os.path.abspath(__file__))
BURN = os.path.join(HERE, "burn.py")
PY = sys.executable

def calibrate():
    t = time.perf_counter(); subprocess.run([PY, "-I", BURN, "1", "2000000"], check=True)
    one = time.perf_counter() - t
    t = time.perf_counter(); subprocess.run([PY, "-I", BURN, "0", "1"], check=True)
    start = time.perf_counter() - t
    return int(2000000 / max(1e-3, one - start) * 0.01), start  # iterations per 10 ms

def run_group(n_procs, units, iters):
    t0 = time.perf_counter()
    ps = [subprocess.Popen([PY, "-I", BURN, str(units), str(iters)]) for _ in range(n_procs)]
    ends = []
    for p in ps:
        p.wait(); ends.append(time.perf_counter() - t0)
    return ends

def main(out):
    iters, start = calibrate()
    units = 100  # ~1 s of CPU per burner
    rows = []
    base = statistics.median(max(run_group(1, units, iters)) for _ in range(3))
    for rep in range(3):
        for k in range(1, 9):
            w = run_group(k, units, iters)
            rows.append(dict(rep=rep, kind="k", load=k, wall=max(w), mean=statistics.mean(w),
                             slowdown=max(w) / base, model=max(1.0, k / os.cpu_count())))
        # dispatcher slot mixes: 3 local slots, big task = 2 burners
        for mix, n in (("sss", 3), ("bss", 4), ("bbs", 5), ("bbb", 6)):
            w = run_group(n, units, iters)
            rows.append(dict(rep=rep, kind="mix:" + mix, load=n, wall=max(w), mean=statistics.mean(w),
                             slowdown=max(w) / base, model=max(1.0, n / os.cpu_count())))
    json.dump(dict(cpus=os.cpu_count(), iters_per_10ms=iters, py_start_s=start, base_s=base, rows=rows),
              open(out, "w"), indent=1)
    print("cpus", os.cpu_count(), "iters/10ms", iters, "start", round(start, 3), "base", round(base, 3))
    for k in sorted({r["kind"] + "|" + str(r["load"]) for r in rows}, key=lambda s: (s.split("|")[0][0], int(s.split("|")[1]))):
        kind, load = k.split("|")
        sl = [r["slowdown"] for r in rows if r["kind"] == kind and r["load"] == int(load)]
        mod = [r["model"] for r in rows if r["kind"] == kind and r["load"] == int(load)][0]
        print(f"{kind:8s} load={load} slowdown median={statistics.median(sl):.3f} min={min(sl):.3f} max={max(sl):.3f} model={mod:.3f}")

if __name__ == "__main__":
    main(sys.argv[1])
