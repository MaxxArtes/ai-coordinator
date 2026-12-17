import sys, time, tempfile, cProfile, pstats, io
sys.path.insert(0, sys.argv[1])
t0=time.perf_counter()
from ai_coordinator.storage import Store
t1=time.perf_counter()
d=tempfile.mkdtemp()
Store(d).db.close()  # first: creates
t2=time.perf_counter()
pr=cProfile.Profile(); pr.enable()
s=Store(d)
pr.disable()
t3=time.perf_counter()
print("import %.1f ms  first %.1f ms  reopen %.1f ms"%((t1-t0)*1e3,(t2-t1)*1e3,(t3-t2)*1e3))
st=io.StringIO(); pstats.Stats(pr,stream=st).sort_stats("cumulative").print_stats(25); print(st.getvalue()[:5000])
