import concurrent.futures
import copy
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from desktop.engineering_ledger import EngineeringLedger,check_regression
from desktop.release_review import ReviewError

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"experiments.sqlite"
        self.db=EngineeringLedger(self.path)
        self.plan={"schema":"skell-engineering-plan-v1","hypothesis":"Bound callback cost","baseline":"a"*40,"candidate":"b"*40,"environment":"c"*64,"metric":"callback_ns","unit":"ns","limit":100,"strategy":"d"*64,"seed":1,"budget":1000,"cases":[{"input":str(i)*64,"partition":"reproduction" if i<=2 else "holdout"} for i in range(1,5)]}
    def measurements(self):
        return [{**c,"baseline":120,"candidate":90} for c in self.plan["cases"]]
    def test_reopen_immutable_and_negative_outcome(self):
        p=self.db.register(self.plan)
        rows=self.measurements();rows[-1]["candidate"]=130
        r=self.db.complete(p["id"],rows)
        self.assertEqual(r["comparison"]["verdict"],"hypothesis_not_supported")
        self.assertFalse(r["release_authorized"])
        db=EngineeringLedger(self.path)
        self.assertEqual(db.inspect(p["id"])["comparison"],r["comparison"])
        self.assertEqual(db.complete(p["id"],list(reversed(rows))),r)
        with self.assertRaises(ReviewError):db.complete(p["id"],self.measurements())
    def test_rewording_and_order_cannot_repeat(self):
        p=self.db.register(self.plan)
        clone=copy.deepcopy(self.plan);clone["hypothesis"]="Same experiment renamed";clone["cases"].reverse()
        self.assertEqual(self.db.register(clone),p)
        clone["seed"]=2
        other=self.db.register(clone)
        self.assertNotEqual(other["id"],p["id"])
        self.assertEqual(other["family"],p["family"])
        self.assertEqual(len(self.db.inspect(p["id"])["related"]),2)
    def test_workload_substitution_and_missing_registration(self):
        p=self.db.register(self.plan);rows=self.measurements()
        rows[0]["partition"]="holdout"
        with self.assertRaises(ReviewError):self.db.complete(p["id"],rows)
        with self.assertRaises(ReviewError):self.db.complete("e"*64,self.measurements())
        self.assertEqual(self.db.inspect(p["id"])["state"],"registered")
    def test_concurrent_registration_and_completion(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            out=list(pool.map(lambda _:EngineeringLedger(self.path).register(self.plan),range(12)))
            self.assertEqual(len({r["id"] for r in out}),1)
            key=out[0]["id"]
            results=list(pool.map(lambda _:EngineeringLedger(self.path).complete(key,self.measurements()),range(12)))
        self.assertTrue(all(r==results[0] for r in results))
    def test_regression_requirement_executable_checker(self):
        r=self.db.complete(self.db.register(self.plan)["id"],self.measurements())
        spec=r["comparison"]["regression_requirement"]
        observations=[{"sha256":c["sha256"],"partition":c["partition"],"value":95} for c in spec["inputs"]]
        self.assertTrue(check_regression(spec,observations,self.plan["environment"])["passed"])
        observations[0]["value"]=101
        self.assertEqual(check_regression(spec,observations,self.plan["environment"])["failed"],[observations[0]["sha256"]])
        with self.assertRaises(ReviewError):check_regression(spec,observations[:-1],self.plan["environment"])
        with self.assertRaises(ReviewError):check_regression(spec,observations,"f"*64)
    def test_tampered_result_rejected(self):
        r=self.db.complete(self.db.register(self.plan)["id"],self.measurements())
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute("UPDATE engineering_results SET result=? WHERE id=?",(b'{}',r["id"]))
        with self.assertRaises(ReviewError):self.db.inspect(r["id"])

    def test_no_open_database_handle_after_operations(self):
        p=self.db.register(self.plan)
        self.db.complete(p["id"],self.measurements())
        self.db.inspect(p["id"])
        renamed=self.path.with_suffix(".renamed")
        # Windows refuses this rename if any ledger connection is leaked.
        self.path.rename(renamed)
        renamed.rename(self.path)
        self.assertEqual(self.db.inspect(p["id"])["state"],"completed")
