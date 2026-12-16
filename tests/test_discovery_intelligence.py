import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
from desktop.discovery_intelligence import allocate_discovery,evidence_groups
from desktop.engineering_ledger import EngineeringLedger
from desktop.release_review import ReviewError

def ident(s):return hashlib.sha256(str(s).encode()).hexdigest()
A,B,C=map(ident,("a","b","c"))
def context():return {"baseline":"a"*40,"environment":ident("environment"),"metric":"error","unit":"count","limit":0,"budget":100}
def workload(n):return [ident((n,i)) for i in range(4)]
def row(i,arm,ok,work=None):
    return {"id":ident(("row",i)),"strategy":arm,"context":context(),"inputs":work or workload(i),"reproduced":True,"supported":ok}
def request():return {"schema":"skell-discovery-request-v1","context":context(),"strategies":[C,B,A],"target_inputs":workload("target"),"total_budget":2007,"seed":7}

class DiscoveryTests(unittest.TestCase):
    def test_cold_start_bounded_and_deterministic(self):
        r=request();a=allocate_discovery(r,[])
        self.assertEqual(a,allocate_discovery({**r,"strategies":[A,B,C],"target_inputs":list(reversed(r["target_inputs"]))},[]))
        self.assertEqual(a["allocated_budget"],2000)
        self.assertEqual(a["unallocated_budget"],7)
        self.assertEqual(len(a["schedule"]),20)
        self.assertEqual(len({x["seed"] for x in a["schedule"]}),20)
        self.assertTrue(all(x["trials"]>=1 for x in a["strategies"]))
        self.assertEqual(sum(x["purpose"]=="explore" for x in a["schedule"]),5)
        self.assertFalse(a["release_authorized"])
    def test_learning_and_context_exclusion(self):
        h=[row(i,A,True) for i in range(6)]+[row(i+10,B,False) for i in range(6)]
        leak=row(99,B,True,workload("target"));wrong=row(100,B,True);wrong["context"]["budget"]=200
        unreproduced=row(101,C,False);unreproduced["reproduced"]=False
        a=allocate_discovery(request(),h+[leak,wrong,unreproduced])
        s={x["strategy"]:x for x in a["strategies"]}
        self.assertGreater(s[A]["trials"],s[B]["trials"])
        self.assertEqual(a["excluded"],{"context_or_strategy":1,"target_overlap":1,"unreproduced":1})
        self.assertEqual(s[A]["success_groups"],6)
    def test_transitive_overlap_and_conservative_failure(self):
        x,y,z=workload(1),workload(2),workload(3)
        a=row(1,A,True,x);b=row(2,A,True,[x[0],y[0],y[1],y[2]])
        c=row(3,A,False,[y[1],z[0],z[1],z[2]])
        self.assertEqual(evidence_groups([a,b,c]),(0,1))
        self.assertEqual(evidence_groups([c,a,b]),(0,1))
        self.assertEqual(evidence_groups([a,row(4,A,True,workload(4))]),(2,2))
    def test_invalid_budget_duplicate_and_forged_outcome(self):
        r=request()
        for bad in (True,200,25700):
            with self.assertRaises(ReviewError):allocate_discovery({**r,"total_budget":bad},[])
        h=row(1,A,True)
        with self.assertRaises(ReviewError):allocate_discovery(r,[h,h])
        with self.assertRaises(ReviewError):allocate_discovery(r,[{**h,"reproduced":False}])
    def test_real_ledger_snapshot_and_pending_exclusion(self):
        with tempfile.TemporaryDirectory() as td:
            db=EngineeringLedger(Path(td)/"ledger.sqlite")
            def plan(n,arm):
                return {"schema":"skell-engineering-plan-v1","hypothesis":"fixture","candidate":"b"*40,
                        **context(),"strategy":arm,"seed":n,
                        "cases":[{"input":x,"partition":"reproduction" if i<2 else "holdout"} for i,x in enumerate(workload(n))]}
            p=plan(1,A)
            k=db.register(p)["id"]
            db.complete(k,[{**x,"baseline":1,"candidate":0} for x in p["cases"]])
            db.register(plan(2,B))
            h=db.discovery_snapshot()
            self.assertEqual(len(h),1)
            self.assertNotIn("measurements",h[0])
            self.assertTrue(h[0]["supported"])
            a=allocate_discovery(request(),h)
            self.assertEqual(sum(x["groups"] for x in a["strategies"]),1)
