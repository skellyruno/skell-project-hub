"""Controlled synthetic optimization comparison, not product benchmarking.

Three actual search operators solve 12-bit optimization objectives with the
same number of objective evaluations. Training/target tasks use distinct
objective identities. Trial budget selected in a training-only pilot. The fixed benchmark is not
evidence of unseen real engineering problems or universal superiority.
"""
import hashlib
import json
import random
from pathlib import Path
import sys
from desktop.discovery_intelligence import allocate_discovery

def ident(x):return hashlib.sha256(str(x).encode()).hexdigest()
ARMS={ident("uniform"):"uniform",ident("coordinate"):"coordinate",ident("block"):"block"}
ORDER=sorted(ARMS)
PER_INPUT=64
COST=PER_INPUT*4
TRIALS=12
# Injective workload construction. Different RNG seeds alone are not enough:
# the original benchmark could generate identical 12-bit targets.
TARGETS=list(range(4096))
random.Random(91731).shuffle(TARGETS)
INITIAL_TARGETS={random.Random(i).randrange(4096) for i in list(range(64))+list(range(10000,10096))}
FRESH=[i for i in range(1000,4096) if TARGETS[i] not in INITIAL_TARGETS][:96]
assert len(FRESH)==96 and len(set(TARGETS))==4096
assert not set(TARGETS[i] for i in range(64)).intersection(TARGETS[i] for i in FRESH)
def task(seed,kind):
    target=TARGETS[seed]
    def score(x):
        mask=x^target
        if kind=="smooth":return mask.bit_count()
        # Deceptive four-bit blocks: all correct is optimal, but intermediate
        # values can be worse than the all-wrong local optimum.
        return sum(0 if (k:=((mask>>i)&15).bit_count())==0 else 5-k for i in (0,4,8))
    return score
def search(arm,seed,objective):
    rng=random.Random(seed)
    x=rng.randrange(4096);best=objective(x)
    for _ in range(PER_INPUT-1):
        if ARMS[arm]=="uniform":y=rng.randrange(4096)
        elif ARMS[arm]=="coordinate":y=x^(1<<rng.randrange(12))
        else:y=x^(((1<<4)-1)<<(4*rng.randrange(3))) if rng.randrange(2)==0 else x^(1<<rng.randrange(12))
        value=objective(y)
        if value<=best:x,best=y,value
    return best
def run_trial(arm,seed,task_seeds,kind):
    return all(v==0 for v in [search(arm,seed+i,task(t,kind)) for i,t in enumerate(task_seeds)])
def context(kind):
    return {"baseline":"a"*40,"environment":ident(("synthetic",kind)),"metric":"objective_error","unit":"count","limit":0,"budget":COST}
def hashes(seeds,kind):return [ident((kind,TARGETS[s])) for s in seeds]
def bench():
    report={"schema":"skell-discovery-synthetic-v1","objective_evaluations_per_trial":COST,
            "target_trials_per_method_per_group":TRIALS,"training_groups_per_strategy":16,
            "target_groups_per_objective":24,"training_evaluations_per_objective":16*len(ORDER)*COST,
            "training_target_objectives_disjoint":True,"target_objectives_disjoint_from_initial_benchmark":True,
            "budget_selected_on_training_only":True,"results":{},"release_authorized":False}
    for kind in ("smooth","deceptive"):
        hist=[];ctx=context(kind)
        for arm in ORDER:
            for i in range(16):
                ts=list(range(4*i,4*i+4))
                hist.append({"id":ident((kind,arm,i)),"strategy":arm,"context":ctx,"inputs":hashes(ts,kind),
                             "reproduced":True,"supported":run_trial(arm,1000+i*7,ts,kind)})
        totals={m:{"successful_trials":0,"groups_solved":0,"evaluations":0} for m in ("adaptive","uniform_budget","greedy")}
        counts={a:sum(r["supported"] for r in hist if r["strategy"]==a) for a in ORDER}
        best=min(ORDER,key=lambda a:(-counts[a],a))
        for g in range(24):
            ts=FRESH[4*g:4*g+4]
            req={"schema":"skell-discovery-request-v1","context":ctx,"strategies":ORDER,"target_inputs":hashes(ts,kind),
                 "total_budget":TRIALS*COST,"seed":5000+g}
            allocation=allocate_discovery(req,hist)
            # Matched per-arm random streams; any method's kth trial of an
            # arm uses the same seed. All methods expend the entire budget.
            schedules={"adaptive":[s["strategy"] for s in allocation["schedule"]],
                       "uniform_budget":[ORDER[i%len(ORDER)] for i in range(TRIALS)],
                       "greedy":[best]*TRIALS}
            for name,schedule in schedules.items():
                used={a:0 for a in ORDER};outcomes=[]
                for arm in schedule:
                    seed=20000+100*g+used[arm];used[arm]+=1
                    outcomes.append(run_trial(arm,seed,ts,kind))
                totals[name]["successful_trials"]+=sum(outcomes)
                totals[name]["groups_solved"]+=any(outcomes)
                totals[name]["evaluations"]+=len(schedule)*COST
        report["results"][kind]={"training_successes":{ARMS[a]:counts[a] for a in ORDER},"methods":totals}
    return report
if __name__=="__main__":
    r=bench()
    if len(sys.argv)!=2:raise SystemExit("usage: python -m tests.discovery_benchmark OUTPUT")
    with Path(sys.argv[1]).open("x",encoding="utf-8") as f:json.dump(r,f,sort_keys=True,indent=2)
    print(json.dumps(r,sort_keys=True))
