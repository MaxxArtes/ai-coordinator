"""Threaded, in-process proof of independent subscriptions to pure reads."""
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import RLock
import uuid


@dataclass(frozen=True)
class Request:
    project: str
    scope: str
    version: str
    query: tuple[int, int]


@dataclass(frozen=True)
class Subscription:
    id: str
    principal: str
    request: Request


@dataclass
class Operation:
    future: Future
    members: dict[str, Subscription] = field(default_factory=dict)


class Unavailable(RuntimeError):
    pass


class SharedReads:
    """No implicit grants and no retry after a failed owner."""
    def __init__(self,pool:ThreadPoolExecutor,source,limit=16):
        self.pool=pool
        self.source=source
        self.limit=limit
        self.lock=RLock()
        self.grants=set()
        self.version={}
        self.operations={}
        self.counters=Counter()

    def set_version(self,project,version):
        with self.lock:
            self.version[project]=version

    def authorize(self,principal,project,scope):
        with self.lock:
            self.grants.add((principal,project,scope))

    def revoke(self,principal,project,scope):
        with self.lock:
            self.grants.discard((principal,project,scope))

    def _admit(self,principal,request):
        if (principal,request.project,request.scope) not in self.grants:
            raise Unavailable("not_authorized")
        if self.version.get(request.project)!=request.version:
            raise Unavailable("inactive_snapshot")

    def subscribe(self,principal,request):
        with self.lock:
            self._admit(principal,request)
            operation=self.operations.get(request)
            if operation is None:
                if len(self.operations)>=self.limit:
                    raise Unavailable("capacity")
                operation=Operation(self.pool.submit(self.source,request))
                self.operations[request]=operation
                self.counters["starts"]+=1
            elif len(operation.members)>=self.limit:
                raise Unavailable("capacity")
            else:
                self.counters["joins"]+=1
            handle=Subscription(uuid.uuid4().hex,principal,request)
            operation.members[handle.id]=handle
            return handle

    def cancel(self,handle):
        with self.lock:
            op=self.operations.get(handle.request)
            if op is None or op.members.get(handle.id)!=handle:
                return
            del op.members[handle.id]
            self.counters["cancelled"]+=1
            self._retire(handle.request,op)

    def _retire(self,request,op):
        if not op.members:
            if op.future.done():
                if self.operations.get(request) is op:
                    del self.operations[request]
            else:
                op.future.add_done_callback(lambda _: self._retire_after_completion(request,op))

    def _retire_after_completion(self,request,op):
        with self.lock:
            self._retire(request,op)

    def result(self,handle,timeout=2):
        with self.lock:
            op=self.operations.get(handle.request)
            if op is None or op.members.get(handle.id)!=handle:
                raise Unavailable("subscription_inactive")
            self._admit(handle.principal,handle.request)
        value=op.future.result(timeout=timeout)
        with self.lock:
            if op.members.get(handle.id)!=handle:
                raise Unavailable("subscription_inactive")
            self._admit(handle.principal,handle.request)
            del op.members[handle.id]
            self.counters["delivered"]+=1
            self._retire(handle.request,op)
            return value
