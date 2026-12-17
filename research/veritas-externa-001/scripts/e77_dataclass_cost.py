import sys, time, dataclasses, collections
sys.path.insert(0, sys.argv[1])
orig=dataclasses._process_class
acc=collections.defaultdict(float); cnt=collections.Counter()
def wrap(cls,*a,**k):
    t=time.perf_counter(); r=orig(cls,*a,**k); acc[cls.__module__]+=time.perf_counter()-t; cnt[cls.__module__]+=1; return r
dataclasses._process_class=wrap
t=time.perf_counter()
import ai_coordinator.storage
tot=time.perf_counter()-t
s=sum(acc.values())
print(f"import storage {tot*1e3:.1f} ms; @dataclass total {s*1e3:.1f} ms in {sum(cnt.values())} classes")
for m,v in sorted(acc.items(),key=lambda x:-x[1])[:12]: print(f"  {v*1e3:5.1f} ms {cnt[m]:3d} {m}")
