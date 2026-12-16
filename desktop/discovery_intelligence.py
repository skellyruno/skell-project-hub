"""Bounded local discovery-strategy allocation. Advisory, not an executor.

Exact-context, equal declared trial cost only. Overlapping workloads count
as one conservative evidence group. A beta(1,1) smoothed score is a ranking
heuristic, not a calibrated success probability. No production promotion.
"""
from __future__ import annotations
import argparse
import hashlib
from fractions import Fraction
import json
from pathlib import Path
import re
try:
    from .engineering_ledger import EngineeringLedger, MAX_RECORD, MAX_PLANS, strict, digest
    from .release_review import require, exact_hex
except ImportError:
    from engineering_ledger import EngineeringLedger, MAX_RECORD, MAX_PLANS, strict, digest
    from release_review import require, exact_hex

CONTEXT={"baseline","environment","metric","unit","limit","budget"}
MAX_STRATEGIES=16
MAX_TRIALS=256

def valid_context(c):
    return (type(c) is dict and set(c)==CONTEXT and exact_hex(c["baseline"],40)
            and exact_hex(c["environment"],64) and type(c["metric"]) is str
            and re.fullmatch("[a-z][a-z0-9_]{0,63}",c["metric"]) is not None
            and c["unit"] in ("ns","bytes","count","error_ppm")
            and type(c["limit"]) is int and 0<=c["limit"]<2**63
            and type(c["budget"]) is int and 0<c["budget"]<2**63)

def inputs(v):
    return (type(v) is list and 4<=len(v)<=128
            and all(exact_hex(x,64) for x in v) and len(set(v))==len(v))

def evidence_groups(rows):
    """Connected components of shared workload identities, including
    transitive overlap. Any failed observation makes the group unsuccessful.
    This is conservative grouping, not proof that distinct groups are independent.
    """
    parents=list(range(len(rows)));owner={}
    def find(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]];i=parents[i]
        return i
    for i,r in enumerate(rows):
        for x in r["inputs"]:
            if x in owner:parents[find(i)]=find(owner[x])
            else:owner[x]=i
    outcomes={}
    for i,r in enumerate(rows):
        k=find(i);outcomes[k]=outcomes.get(k,True) and r["supported"]
    return sum(outcomes.values()),len(outcomes)

def allocate_discovery(request,history):
    require(type(request) is dict and set(request)=={"schema","context","strategies","target_inputs","total_budget","seed"} and request["schema"]=="skell-discovery-request-v1","Invalid discovery request")
    c=request["context"];require(valid_context(c),"Invalid discovery context")
    arms=request["strategies"]
    require(type(arms) is list and 2<=len(arms)<=MAX_STRATEGIES and all(exact_hex(a,64) for a in arms) and len(set(arms))==len(arms),"Invalid strategy pool")
    arms=sorted(arms)
    target=request["target_inputs"];require(inputs(target),"Invalid target workloads")
    total=request["total_budget"];seed=request["seed"]
    require(type(total) is int and 0<total<2**63 and type(seed) is int and 0<=seed<2**63,"Invalid budget or seed")
    slots,unused=divmod(total,c["budget"])
    require(len(arms)<=slots<=MAX_TRIALS,"Budget must allow at least one trial per strategy and at most 256 trials")
    require(type(history) is list and len(history)<=MAX_PLANS,"Invalid discovery history")
    groups={a:[] for a in arms};seen=set()
    excluded={"context_or_strategy":0,"target_overlap":0,"unreproduced":0}
    # Inspect every row before ranking. Never accept a precomputed score.
    for row in history:
        require(type(row) is dict and set(row)=={"id","strategy","context","inputs","reproduced","supported"} and exact_hex(row["id"],64) and row["id"] not in seen and exact_hex(row["strategy"],64) and valid_context(row["context"]) and inputs(row["inputs"]) and type(row["reproduced"]) is bool and type(row["supported"]) is bool and (row["reproduced"] or not row["supported"]),"Invalid history observation")
        seen.add(row["id"])
        if row["context"]!=c or row["strategy"] not in groups:
            excluded["context_or_strategy"]+=1;continue
        if set(row["inputs"]).intersection(target):
            excluded["target_overlap"]+=1;continue
        if not row["reproduced"]:
            excluded["unreproduced"]+=1;continue
        groups[row["strategy"]].append(row)
    stats={}
    for a in arms:
        successes,count=evidence_groups(groups[a])
        stats[a]={"observations":len(groups[a]),"groups":count,"success_groups":successes,
                  "score":Fraction(successes+1,count+2)}
    # Fixed 25% exploration quota, at least one trial for every strategy.
    # Remaining trials exploit the highest smoothed evidence score. This
    # static batch does not invent outcomes from allocated but unrun trials.
    explore=max(len(arms),(slots+3)//4)
    counts={a:0 for a in arms};schedule=[]
    def tie(a,i):
        return digest({"seed":seed,"strategy":a,"slot":i})
    for i in range(slots):
        if i<len(arms):
            candidates=[a for a in arms if counts[a]==0]
            a=min(candidates,key=lambda x:(stats[x]["groups"],tie(x,i)))
        elif i<explore:
            a=min(arms,key=lambda x:(stats[x]["groups"]+counts[x],tie(x,i)))
        else:
            a=min(arms,key=lambda x:(-stats[x]["score"],counts[x],tie(x,i)))
        counts[a]+=1
        trial_seed=int(digest({"seed":seed,"strategy":a,"slot":i})[:15],16)
        schedule.append({"strategy":a,"seed":trial_seed,"budget":c["budget"],"purpose":"explore" if i<explore else "exploit"})
    summaries=[]
    for a in arms:
        s=stats[a];score=s["score"]
        summaries.append({"strategy":a,"observations":s["observations"],"groups":s["groups"],"success_groups":s["success_groups"],
                          "score":{"numerator":score.numerator,"denominator":score.denominator},"trials":counts[a],
                          "hypothesis":"replicate_on_fresh_workloads" if s["success_groups"] else "investigate_unconfirmed_strategy"})
    return {"schema":"skell-discovery-allocation-v1","trust":"local_unsigned_observations",
            "request_sha256":digest({**request,"strategies":arms,"target_inputs":sorted(target)}),
            "history_sha256":hashlib.sha256("".join(digest(r) for r in sorted(history,key=lambda r:r["id"])).encode("ascii")).hexdigest(),
            "context":c,"target_inputs":sorted(target),"excluded":excluded,"strategies":summaries,
            "schedule":schedule,"allocated_budget":slots*c["budget"],"unallocated_budget":unused,
            "automatic_execution":False,"release_authorized":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True,type=Path)
    p.add_argument("--request",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    with a.request.open("rb") as f: request=strict(f.read(MAX_RECORD+1))
    # Explicit local ledger only; do not run the proposed experiments.
    require(a.db.is_file(),"Existing engineering ledger required")
    result=allocate_discovery(request,EngineeringLedger(a.db).discovery_snapshot())
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,sort_keys=True,indent=2)
    print("Advisory discovery allocation saved; no execution or release authorization")
if __name__=="__main__":main()
