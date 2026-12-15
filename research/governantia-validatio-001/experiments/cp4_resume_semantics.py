"""Compare resume APIs on an abandoned benign reservation with no worker."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from ai_coordinator.api import Coordinator


def prepare(home,project):
    with Coordinator(home) as core:
        task=core.new_task(project,"fixture: verify resume recovery semantics")
        run,_,_=core.store.reserve(task["id"],"code","fixture",max_calls=3)
        return {"task":task["id"],"run":run}


def run():
    reports=[]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for candidate in range(8):
            project=root/f"project-{candidate}"
            project.mkdir()
            home=root/f"home-{candidate}"
            setup=subprocess.run([sys.executable,"-m","experiments.cp4_resume_semantics",
                                  "--prepare",str(home),str(project)],
                                 capture_output=True,check=True,timeout=5,text=True)
            ids=json.loads(setup.stdout)
            with Coordinator(home) as core:
                before=core.resume(ids["task"])
                api_status=before["recent_runs"][0]["status"]
            assert api_status=="reserved"
            env={**os.environ,"AI_COORDINATOR_HOME":str(home)}
            result=subprocess.run([sys.executable,"-m","ai_coordinator.cli","resume",
                                   "--task",ids["task"]],env=env,check=True,timeout=5,
                                  capture_output=True,text=True)
            resumed=json.loads(result.stdout)
            after=resumed["recent_runs"][0]
            assert after["status"]=="interrupted" and after["exit_code"] is None
            assert after["ended"] is None and after["id"]==ids["run"]
            with Coordinator(home) as core:
                readback=core.resume(ids["task"])
                assert readback["recent_runs"][0]["status"]=="interrupted"
            reports.append({"fixture":candidate,"before_api":api_status,"after_cli":after["status"],
                            "after_api":readback["recent_runs"][0]["status"],
                            "exit_code":after["exit_code"],"ended":after["ended"],
                            "cli_contextual_insights":"contextual_insights" in resumed,
                            "api_contextual_insights":"contextual_insights" in before,
                            "worker_started":False})
    return reports


if __name__=="__main__":
    value=prepare(Path(sys.argv[2]),Path(sys.argv[3])) if len(sys.argv)>1 else run()
    print(json.dumps(value,indent=2))
