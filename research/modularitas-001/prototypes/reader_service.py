"""Private child-process prototype. Local read contracts only."""
import json
import sys

from ai_coordinator import __version__
from ai_coordinator.api import Coordinator


VERSION = 1


def request(core, body):
    if body.get("version") != VERSION:
        return {"error":"CONTRACT_UNSUPPORTED"}
    operation = body.get("operation")
    if operation == "describe":
        return {"result":{"contract":VERSION,"product":__version__,"effects":False,
                          "capabilities":["route.list","task.get"]}}
    if operation == "route.list":
        return {"result":core.routes()}
    if operation == "task.get" and isinstance(body.get("task_id"),str):
        try:
            return {"result":core.resume(body["task_id"])}
        except ValueError:
            return {"error":"TASK_UNAVAILABLE"}
    return {"error":"OPERATION_UNAVAILABLE"}


def main():
    with Coordinator() as core:
        for line in sys.stdin:
            body = json.loads(line)
            reply = dict(request(core, body), id=body["id"])
            print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
