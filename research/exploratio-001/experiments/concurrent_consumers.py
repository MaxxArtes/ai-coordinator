"""Exercise actual threads; grants and source versions are synthetic fixtures."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from threading import Barrier, Event
from time import perf_counter_ns

from prototypes.shared_reads import Request, SharedReads, Unavailable


SCENARIOS=("normal","cancel_first","revoke_one","version_changed","separate_scope","owner_failed")


def run_campaign():
    rows=[]
    for repetition in range(8):
        for scenario in SCENARIOS:
            with ThreadPoolExecutor(max_workers=4) as execution:
                started,proceed=Event(),Event()
                def source(request):
                    started.set()
                    if not proceed.wait(3):
                        raise RuntimeError("source fixture timeout")
                    if scenario=="owner_failed":
                        raise OSError("fixture_read_failed")
                    return sum(range(*request.query))

                ops=SharedReads(execution,source)
                request=Request("p1","read","v1",(1,5))
                n=6
                gate=Barrier(n)
                for i in range(n):
                    ops.authorize(f"reader-{i}","p1","read")
                ops.authorize("reader-5","p1","other-scope")
                ops.set_version("p1","v1")
                def subscribe(i):
                    gate.wait(3)
                    req=replace(request,scope="other-scope") if (
                        scenario=="separate_scope" and i==5) else request
                    return ops.subscribe(f"reader-{i}",req)
                tick=perf_counter_ns()
                try:
                    with ThreadPoolExecutor(max_workers=n) as clients:
                        subscriptions=list(clients.map(subscribe,range(n)))
                    assert started.wait(3)
                    if scenario=="cancel_first":
                        ops.cancel(subscriptions[0])
                    elif scenario=="revoke_one":
                        ops.revoke("reader-0","p1","read")
                    elif scenario=="version_changed":
                        ops.set_version("p1","v2")
                    proceed.set()
                    denied={}
                    for handle in subscriptions:
                        try:
                            assert ops.result(handle)==10
                        except (Unavailable,OSError) as exc:
                            denied[handle.principal]=str(exc)
                            ops.cancel(handle)
                    condition = {"normal":0,"cancel_first":1,"revoke_one":1,"version_changed":6,
                                 "separate_scope":0,"owner_failed":6}[scenario]
                    assert len(denied)==condition
                    assert ops.counters["delivered"]+len(denied)==n
                    assert ops.counters["starts"]==(2 if scenario=="separate_scope" else 1)
                    rows.append(dict(scenario=scenario,repetition=repetition,denied=denied,
                                     elapsed_ns=perf_counter_ns()-tick,**ops.counters))
                finally:
                    proceed.set()
    return rows


if __name__=="__main__":
    print(json.dumps(run_campaign(),separators=(",",":")))
