"""FIFO and age protection under previously unused seeds."""
from experiments.governance import audit,fixture,simulate,SCENARIOS


def run():
    rows=[]
    for seed in range(46400,46432):
        for scene in SCENARIOS:
            for arm in "BCDF":
                result=simulate(seed,scene,arm)
                faults=audit(fixture(seed,scene),scene,result.pop("trace"))
                assert not faults
                rows.append({**result,"violations":faults})
    return rows
