"""Exact matched-workload engineering comparison and regression specification.

Measurements are supplied observations, not independently verified proof.
No code execution, arbitrary scripts, release authorization or claims of
statistical significance. Preserve negative outcomes as well as positive.
"""
import hashlib
import json
import re
from fractions import Fraction
try:
    from .release_review import require,exact_hex
except ImportError:
    from release_review import require,exact_hex

def compare_experiment(d):
    fields={"schema","hypothesis","baseline","candidate","environment","metric","unit","limit","cases"}
    require(type(d) is dict and set(d)==fields and d["schema"]=="skell-engineering-experiment-v1","Invalid experiment contract")
    require(type(d["hypothesis"]) is str and 0<len(d["hypothesis"])<=256 and all(32<=ord(c)<127 for c in d["hypothesis"]),"Bounded hypothesis required")
    require(exact_hex(d["baseline"],40) and exact_hex(d["candidate"],40) and d["baseline"]!=d["candidate"] and exact_hex(d["environment"],64),"Distinct source revisions and environment digest required")
    require(type(d["metric"]) is str and re.fullmatch("[a-z][a-z0-9_]{0,63}",d["metric"]) and d["unit"] in ("ns","bytes","count","error_ppm"),"Unsupported lower-is-better metric")
    limit=d["limit"]
    require(type(limit) is int and 0<=limit<2**63,"Predeclared nonnegative upper bound required")
    cases=d["cases"]
    require(type(cases) is list and 4<=len(cases)<=128,"Matched cases required")
    seen=set();partitions={"reproduction":[],"holdout":[]}
    for c in cases:
        require(type(c) is dict and set(c)=={"input","partition","baseline","candidate"} and exact_hex(c["input"],64) and c["input"] not in seen and c["partition"] in partitions,"Invalid or duplicate matched input")
        seen.add(c["input"])
        require(all(type(c[k]) is int and 0<=c[k]<2**63 for k in ("baseline","candidate")),"Invalid integer observation")
        partitions[c["partition"]].append(c)
    require(all(len(v)>=2 for v in partitions.values()),"Separate reproduction and holdout observations required")
    def summarize(rows):
        delta=Fraction(sum(c["baseline"]-c["candidate"] for c in rows),len(rows))
        return {"samples":len(rows),"baseline_max":max(c["baseline"] for c in rows),"candidate_max":max(c["candidate"] for c in rows),"mean_reduction":{"numerator":delta.numerator,"denominator":delta.denominator}}
    reproduced=any(c["baseline"]>limit for c in partitions["reproduction"])
    passes=all(c["candidate"]<=limit for c in cases)
    no_pair_regression=all(c["candidate"]<=c["baseline"] for c in cases)
    verdict="candidate_supported" if reproduced and passes and no_pair_regression else "hypothesis_not_supported"
    canonical=json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
    return {"schema":"skell-engineering-comparison-v1","trust":"supplied_observations_only",
            "experiment_sha256":hashlib.sha256(canonical).hexdigest(),"baseline":d["baseline"],"candidate":d["candidate"],
            "verdict":verdict,"reproduced":reproduced,"candidate_within_limit":passes,"no_pair_regression":no_pair_regression,
            "partitions":{k:summarize(v) for k,v in partitions.items()},
            "regression_requirement":{"metric":d["metric"],"unit":d["unit"],"maximum":limit,"environment":d["environment"],
                                      "inputs":[{"sha256":c["input"],"partition":c["partition"]} for c in cases]},
            "independent_qualification_required":True,"release_authorized":False}
