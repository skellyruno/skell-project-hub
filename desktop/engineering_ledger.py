"""Persistent local experiment registration and result retention.

No code execution or automatic re-run. Local observations are unsigned;
this ledger cannot establish independent measurement or release authority.
Use a dedicated operator-owned database, never a customer settings store.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import time
try:
    from .engineering_experiment import compare_experiment
    from .release_review import require, exact_hex
except ImportError:
    from engineering_experiment import compare_experiment
    from release_review import require, exact_hex

MAX_RECORD=65536
MAX_PLANS=2048
PLAN_KEYS={"schema","hypothesis","baseline","candidate","environment","metric","unit","limit","cases","strategy","seed","budget"}
EXPERIMENT_KEYS={"hypothesis","baseline","candidate","environment","metric","unit","limit"}
def canonical(d):
    raw=json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
    require(len(raw)<=MAX_RECORD,"Engineering record exceeds limit")
    return raw
def digest(d):
    return hashlib.sha256(canonical(d)).hexdigest()
def strict(raw):
    require(type(raw) is bytes and 0<len(raw)<=MAX_RECORD,"Invalid engineering record size")
    def pairs(items):
        d={}
        for k,v in items:
            require(k not in d,"Duplicate engineering field");d[k]=v
        return d
    return json.loads(raw.decode("ascii"),object_pairs_hook=pairs)
def plan_experiment(plan,measurements):
    return {"schema":"skell-engineering-experiment-v1",**{k:plan[k] for k in EXPERIMENT_KEYS},"cases":measurements}
def normalize_plan(d):
    require(type(d) is dict and set(d)==PLAN_KEYS and d["schema"]=="skell-engineering-plan-v1","Invalid preregistration contract")
    require(exact_hex(d["strategy"],64) and type(d["seed"]) is int and 0<=d["seed"]<2**63 and type(d["budget"]) is int and 0<d["budget"]<2**63,"Invalid strategy, seed or budget")
    require(type(d["cases"]) is list and 4<=len(d["cases"])<=128,"Invalid preregistered workloads")
    cases=[]
    for c in d["cases"]:
        require(type(c) is dict and set(c)=={"input","partition"} and exact_hex(c["input"],64) and c["partition"] in ("reproduction","holdout"),"Invalid preregistered workload")
        cases.append(dict(c))
    cases.sort(key=lambda c:c["input"])
    # Reuse the comparison validator; zero observations here validate shape
    # only, never record a measurement or support the hypothesis.
    compare_experiment(plan_experiment(d,[{**c,"baseline":0,"candidate":0} for c in cases]))
    return {**d,"cases":cases}
def plan_id(plan):
    # Same actual experiment cannot be disguised by editing prose or order.
    return digest({k:v for k,v in plan.items() if k!="hypothesis"})
def family_id(plan):
    # Group seed/budget/strategy variants for inspection, not a claim of
    # mathematical equivalence or a reason to suppress legitimate replication.
    return digest({k:v for k,v in plan.items() if k not in ("hypothesis","seed","budget","strategy")})

class EngineeringLedger:
    def __init__(self,path):
        self.path=Path(path)
        require(self.path.name not in ("","."),"Dedicated ledger path required")
        with self._transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS engineering_plans (id TEXT PRIMARY KEY, family TEXT NOT NULL, plan BLOB NOT NULL, registered_at INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS engineering_results (id TEXT PRIMARY KEY REFERENCES engineering_plans(id), result BLOB NOT NULL, completed_at INTEGER NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS engineering_family ON engineering_plans(family)")
    @contextmanager
    def _transaction(self):
        db=sqlite3.connect(self.path,timeout=5,isolation_level=None)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()
    def _read(self,db,key):
        row=db.execute("SELECT p.family,p.plan,p.registered_at,r.result,r.completed_at FROM engineering_plans p LEFT JOIN engineering_results r ON p.id=r.id WHERE p.id=?",(key,)).fetchone()
        require(row is not None,"Unregistered experiment")
        family,raw,at,result,done=row
        plan=normalize_plan(strict(raw))
        require(canonical(plan)==raw and plan_id(plan)==key and family_id(plan)==family and type(at) is int and at>0,"Ledger plan integrity mismatch")
        out={"id":key,"family":family,"plan":plan,"registered_at":at,"state":"registered","trust":"local_unsigned_observations","release_authorized":False}
        if result is not None:
            require(type(done) is int and done>=at,"Invalid experiment completion time")
            data=strict(result)
            require(type(data) is dict and set(data)=={"measurements","comparison"},"Invalid stored result")
            observations=self._measurements(plan,data["measurements"])
            comparison=compare_experiment(plan_experiment(plan,observations))
            require(canonical({"measurements":observations,"comparison":comparison})==result,"Ledger result integrity mismatch")
            out.update(state="completed",completed_at=done,comparison=comparison,measurements=observations)
        return out
    def register(self,doc):
        plan=normalize_plan(doc);key=plan_id(plan);family=family_id(plan)
        with self._transaction() as db:
            if db.execute("SELECT 1 FROM engineering_plans WHERE id=?",(key,)).fetchone():
                return self._read(db,key)
            require(db.execute("SELECT COUNT(*) FROM engineering_plans").fetchone()[0]<MAX_PLANS,"Ledger capacity reached; preserve existing records")
            db.execute("INSERT INTO engineering_plans VALUES(?,?,?,?)",(key,family,canonical(plan),int(time.time())))
            return self._read(db,key)
    def _measurements(self,plan,rows):
        require(type(rows) is list and len(rows)==len(plan["cases"]),"Exact registered workload count required")
        for c in rows:
            require(type(c) is dict and set(c)=={"input","partition","baseline","candidate"} and exact_hex(c["input"],64),"Invalid measurement fields")
        rows=sorted(rows,key=lambda c:c["input"])
        require([{"input":c["input"],"partition":c["partition"]} for c in rows]==plan["cases"],"Registered workload or partition changed")
        return rows
    def complete(self,key,rows):
        require(exact_hex(key,64),"Invalid experiment identity")
        with self._transaction() as db:
            entry=self._read(db,key)
            measurements=self._measurements(entry["plan"],rows)
            comparison=compare_experiment(plan_experiment(entry["plan"],measurements))
            raw=canonical({"measurements":measurements,"comparison":comparison})
            if entry["state"]=="completed":
                require(canonical({"measurements":entry["measurements"],"comparison":entry["comparison"]})==raw,"Completed observation is immutable; register a distinct replication")
                return entry
            now=int(time.time())
            require(now>=entry["registered_at"],"Clock moved before registration")
            db.execute("INSERT INTO engineering_results VALUES(?,?,?)",(key,raw,now))
            return self._read(db,key)
    def inspect(self,key):
        require(exact_hex(key,64),"Invalid experiment identity")
        with self._transaction() as db:
            entry=self._read(db,key)
            related=[]
            for (other,) in db.execute("SELECT id FROM engineering_plans WHERE family=? ORDER BY registered_at,id",(entry["family"],)):
                r=self._read(db,other)
                related.append({"id":other,"state":r["state"],"strategy":r["plan"]["strategy"],"seed":r["plan"]["seed"],"budget":r["plan"]["budget"],"verdict":r.get("comparison",{}).get("verdict","unmeasured")})
            return {**entry,"related":related}

    def discovery_snapshot(self):
        """Consistent, validated, minimized local observation snapshot.
        No independent attestation and no exposure of raw measurements or prose.
        """
        with self._transaction() as db:
            rows=db.execute("SELECT id FROM engineering_plans ORDER BY id LIMIT ?",(MAX_PLANS+1,)).fetchall()
            require(len(rows)<=MAX_PLANS,"Ledger capacity exceeded")
            out=[]
            for (key,) in rows:
                r=self._read(db,key)
                if r["state"]!="completed":continue
                p=r["plan"];c=r["comparison"]
                out.append({"id":key,"strategy":p["strategy"],
                            "context":{k:p[k] for k in ("baseline","environment","metric","unit","limit","budget")},
                            "inputs":[x["input"] for x in p["cases"]],
                            "reproduced":c["reproduced"],
                            "supported":c["verdict"]=="candidate_supported"})
            return out

def check_regression(requirement,observations,environment):
    """Evaluate a new supplied run against the exact generated requirement.
    No implied independent testing; environment and input digests must match.
    """
    require(type(requirement) is dict and set(requirement)=={"metric","unit","maximum","environment","inputs"} and exact_hex(environment,64) and requirement["environment"]==environment,"Regression environment or specification mismatch")
    limit=requirement["maximum"]
    require(type(limit) is int and 0<=limit<2**63,"Invalid regression bound")
    require(type(requirement["inputs"]) is list and 4<=len(requirement["inputs"])<=128,"Invalid regression inputs")
    expected={}
    for c in requirement["inputs"]:
        require(type(c) is dict and set(c)=={"sha256","partition"} and exact_hex(c["sha256"],64) and c["partition"] in ("reproduction","holdout") and c["sha256"] not in expected,"Invalid regression input")
        expected[c["sha256"]]=c["partition"]
    require(type(observations) is list and len(observations)==len(expected),"Missing regression observations")
    seen=set();failed=[]
    for c in observations:
        require(type(c) is dict and set(c)=={"sha256","partition","value"} and exact_hex(c["sha256"],64) and c["sha256"] not in seen and expected.get(c["sha256"])==c["partition"] and type(c["value"]) is int and 0<=c["value"]<2**63,"Invalid regression observation")
        seen.add(c["sha256"])
        if c["value"]>limit:failed.append(c["sha256"])
    return {"schema":"skell-engineering-regression-result-v1","trust":"supplied_observations_only","requirement_sha256":digest(requirement),"passed":not failed,"failed":sorted(failed),"release_authorized":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True,type=Path)
    sub=p.add_subparsers(dest="operation",required=True)
    a=sub.add_parser("register");a.add_argument("plan",type=Path)
    a=sub.add_parser("complete");a.add_argument("id");a.add_argument("measurements",type=Path)
    a=sub.add_parser("inspect");a.add_argument("id")
    a=p.parse_args()
    ledger=EngineeringLedger(a.db)
    def read(path):
        with path.open("rb") as f:return strict(f.read(MAX_RECORD+1))
    if a.operation=="register":r=ledger.register(read(a.plan))
    elif a.operation=="complete":r=ledger.complete(a.id,read(a.measurements))
    else:r=ledger.inspect(a.id)
    print(json.dumps(r,indent=2,sort_keys=True))
if __name__=="__main__":main()
