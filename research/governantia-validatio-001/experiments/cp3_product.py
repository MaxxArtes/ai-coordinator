"""Offline wheel and CLI/API contract smoke in an isolated temporary venv."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def call(args,environment,cwd):
    r=subprocess.run(args,env=environment,cwd=cwd,stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE,text=True,encoding="utf-8",timeout=60)
    if r.returncode:
        raise RuntimeError((args[0],r.returncode,r.stderr[-600:]))
    return r.stdout


def build(source,output,environment,tmp):
    call([sys.executable,"-m","pip","wheel","--no-deps","--no-build-isolation",
          "--no-index","-w",str(output),str(source.resolve())],environment,tmp)
    wheel,=output.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        assert archive.testzip() is None
        entry=next(x for x in archive.namelist() if x.endswith("entry_points.txt"))
        assert "ai-coordinator = " in archive.read(entry).decode()
    return wheel


def campaign(public,stable):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        project=root/"project"
        home=root/"home"
        project.mkdir()
        home.mkdir()
        env={"PATH":os.environ["PATH"],"HOME":str(home),"LANG":"C.UTF-8",
             "PYTHONIOENCODING":"utf-8","AI_COORDINATOR_HOME":str(root/"store"),
             "PIP_NO_INDEX":"1","PIP_DISABLE_PIP_VERSION_CHECK":"1"}
        baseline=build(stable,root/"baseline",env,root)
        alpha=build(public,root/"alpha",env,root)
        venv=root/"environment"
        call([sys.executable,"-m","venv","--system-site-packages",str(venv)],env,root)
        python=str(venv/"bin"/"python")
        cli=str(venv/"bin"/"ai-coordinator")
        def install(wheel):
            call([python,"-m","pip","install","--no-index","--no-deps",str(wheel)],env,root)
        def cli_version():
            return call([cli,"--version"],env,root).strip()
        install(baseline)
        original=cli_version()
        task=json.loads(call([cli,"new","--project",str(project),"--goal",
                              "retomada benigna: revisão e ação"],env,root))
        task_id=task["id"]
        version=json.loads(call([cli,"resume","--task",task_id],env,root))["task"]["revision"]
        install(alpha)
        upgraded=cli_version()
        api_code=("import json,sys; from ai_coordinator.api import Coordinator; "
                  "c=Coordinator(); print(json.dumps(c.resume(sys.argv[1]),ensure_ascii=False)); c.close()")
        api=json.loads(call([python,"-c",api_code,task_id],env,root))
        result=json.loads(call([cli,"resume","--task",task_id],env,root))
        shared=("task","recent_runs")
        assert all(api[key]==result[key] for key in shared)
        assert result["task"]["revision"]==version
        cli_only=sorted(set(result)-set(api))
        assert cli_only==["contextual_insights"]
        assert "revisão e ação" in result["task"]["goal"]
        call([python,"-m","pip","uninstall","-y","ai-coordinator"],env,root)
        assert not Path(cli).exists() and (root/"store"/"coordination.sqlite").is_file()
        result={"baseline":original,"upgraded":upgraded,"resume_shared_fields_equal":True,"resume_cli_only_fields":cli_only,
                "unicode_preserved":True,"state_preserved_after_package_uninstall":True,
                "runtime_deps_inherited":True,"workers":0,
                "wheel_sha256":{p.name:sha256(p.read_bytes()).hexdigest() for p in (baseline,alpha)}}
        return result


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--alpha",type=Path,required=True)
    p.add_argument("--stable",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(campaign(a.alpha,a.stable),indent=2))
