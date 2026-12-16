import json
import tempfile
import unittest
from pathlib import Path
from desktop.commerce_review import read_report,ReportError,CHECKS,METRICS

class CommerceReviewTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory();self.addCleanup(root.cleanup)
        self.p=Path(root.name)/"report.json"
        self.d={"schema":"skell-commerce-health-v1","observed_at":1000,"state":"no_local_findings","missing_tables":[],
                "checks":dict.fromkeys(CHECKS,0),"metrics":dict.fromkeys(METRICS,0),"release_authorized":False}
    def read(self,now=1001):
        self.p.write_text(json.dumps(self.d),encoding="utf-8")
        return read_report(self.p,now=now)
    def test_fresh_stale_and_never_authorized(self):
        r=self.read();self.assertTrue(r["fresh"]);self.assertFalse(r["release_authorized"])
        self.assertEqual(self.read(1901)["status"],"stale")
        with self.assertRaises(ReportError): self.read(999)
    def test_review_and_invalid_state(self):
        self.d["checks"]["inbox_review"]=2
        with self.assertRaises(ReportError): self.read()
        self.d["state"]="review"
        self.assertEqual(self.read()["findings"],{"inbox_review":2})
    def test_incomplete_not_healthy(self):
        self.d.update(state="incomplete",missing_tables=["purchase"],checks={},metrics={})
        self.assertEqual(self.read()["status"],"incomplete")
        self.d["missing_tables"]=[]
        with self.assertRaises(ReportError): self.read()
    def test_reject_extra_fields_and_approval(self):
        self.d["email"]="private"
        with self.assertRaises(ReportError): self.read()
        del self.d["email"];self.d["release_authorized"]=True
        with self.assertRaises(ReportError): self.read()
    def test_reject_invalid_numeric_and_duplicates(self):
        self.d["metrics"]["customers"]=True
        with self.assertRaises(ReportError): self.read()
        self.d["metrics"]["customers"]=0
        self.p.write_text(json.dumps(self.d)[:-1]+',"state":"no_local_findings"}',encoding="utf-8")
        with self.assertRaises(ReportError): read_report(self.p,now=1001)
        self.p.write_bytes(b"x"*8193)
        with self.assertRaises(ReportError): read_report(self.p,now=1001)
