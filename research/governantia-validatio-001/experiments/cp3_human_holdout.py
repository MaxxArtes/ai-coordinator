"""Test whether review gating moves waiting before task admission."""
import json
from experiments.cp3_supervision import POLICIES,PROFILES,simulate


def run():
    return [dict(horizon=h,**simulate(seed,p,arm,burst=True,horizon=h))
            for seed in range(46900,46932) for p in PROFILES
            for arm in POLICIES for h in (180,480)]


if __name__=="__main__":
    print(json.dumps(run(),separators=(",",":")))
