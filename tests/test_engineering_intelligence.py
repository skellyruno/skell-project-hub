import copy
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import unittest
import zipfile
from desktop.engineering_evidence import *
from desktop.engineering_experiment import compare_experiment
from desktop.release_review import ReviewError

class EngineeringEvidenceTests(unittest.TestCase):
    def fixture(self,lane):
        repo,rid,wid,path,branch,job,gate,name,member=POLICY[lane]
        head,base,checkout="a"*40,"b"*40,"c"*40
        d={"schema":"skell-reliability-evidence-v1" if lane=="hub" else "skell-prevention-native-v1",
           "repository":repo,"checkout":checkout,"run":1,"attempt":1,"trust":"unsigned_ci_observation_only","all_required_passed":True}
        if lane=="hub":
            d.update(reference=HUB_REFERENCE,cases={k:{"lane":l,"package":p,"required":list(ts),"missing":[],"status":"passed"} for k,(l,p,ts) in HUB_CASES.items()})
        else:d.update(lane=lane,required=list(LANES[lane]),passed=list(LANES[lane]),release_authorized=False)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:z.writestr(member,json.dumps(d))
        raw=buf.getvalue()
        prefix="/repos/"+repo
        rp=prefix+"/actions/runs/1"
        model={rp:{"id":1,"head_sha":head,"workflow_id":wid,"path":path,"head_branch":branch,"status":"completed","conclusion":"success","event":"pull_request","repository":{"id":rid},"head_repository":{"id":rid},"run_attempt":1,"pull_requests":[{"head":{"sha":head,"ref":branch,"repo":{"id":rid}},"base":{"sha":base,"ref":"main","repo":{"id":rid}}}]},
               prefix+"/actions/artifacts/2":{"id":2,"name":name,"expired":False,"workflow_run":{"id":1,"head_sha":head,"repository_id":rid,"head_repository_id":rid},"size_in_bytes":len(raw),"digest":"sha256:"+hashlib.sha256(raw).hexdigest(),"created_at":"2026-12-15T00:00:02Z"},
               prefix+"/commits/"+checkout:{"sha":checkout,"parents":[{"sha":base},{"sha":head}]},
               rp+"/attempts/1/jobs?per_page=100":{"total_count":1,"jobs":[{"name":job,"run_id":1,"run_attempt":1,"head_sha":head,"status":"completed","conclusion":"success","completed_at":"2026-12-15T00:00:03Z","steps":[{"name":gate,"status":"completed","conclusion":"success","completed_at":"2026-12-15T00:00:01Z"}]}]}}
        return head,raw,model,rp
    def test_every_lane(self):
        for lane in POLICY:
            h,raw,m,_=self.fixture(lane)
            r=inspect_evidence(lane,h,1,2,raw,m.__getitem__)
            self.assertFalse(r["release_authorized"])
            self.assertEqual(r["trust"],"ci_provenance_checked_unsigned")
    def test_tampered_artifact_or_run(self):
        h,raw,m,rp=self.fixture("hub")
        with self.assertRaises(ReviewError):inspect_evidence("hub",h,1,2,raw+b"x",m.__getitem__)
        m[rp]["workflow_id"]=999
        with self.assertRaises(ReviewError):inspect_evidence("hub",h,1,2,raw,m.__getitem__)
    def test_wrong_merge_attempt_and_gate(self):
        for kind in ("merge","attempt","gate","time"):
            h,raw,m,rp=self.fixture("dsp-linux")
            job=m[rp+"/attempts/1/jobs?per_page=100"]["jobs"][0]
            if kind=="merge":m["/repos/"+CORE+"/commits/"+"c"*40]["parents"].reverse()
            elif kind=="attempt":job["run_attempt"]=2
            elif kind=="gate":job["steps"][0]["conclusion"]="skipped"
            else:m["/repos/"+CORE+"/actions/artifacts/2"]["created_at"]="2026-12-14T00:00:00Z"
            with self.subTest(kind=kind),self.assertRaises(ReviewError):inspect_evidence("dsp-linux",h,1,2,raw,m.__getitem__)
    def test_policy_substitution(self):
        h,raw,m,rp=self.fixture("license-windows")
        raw_doc=decode_archive(raw,POLICY["license-windows"][-1])[1]
        raw_doc["passed"].pop()
        with self.assertRaises(ReviewError):contract(raw_doc,"license-windows",CORE,"c"*40,1,1)
    def test_checked_in_policy_integrity(self):
        # Normalize git checkout line endings on Windows. The already
        # reviewed local contract must not drift without explicit review.
        source=Path(__file__).resolve().parents[1]/"desktop/engineering_policy.py"
        raw=source.read_text(encoding="utf-8").encode("utf-8")
        blob=b"blob "+str(len(raw)).encode("ascii")+b"\x00"+raw
        self.assertEqual(hashlib.sha1(blob).hexdigest(),"53a5fb6d57e3b21ffdfd40c622d073e32772c1bd")
    def test_snapshot_matches_pinned_core(self):
        path=os.environ.get("SKELL_CORE_POLICY_SOURCE")
        if not path:self.skipTest("Requires pinned actual SkellCore checkout")
        p=runpy.run_path(str(Path(path)/"SkellCore/license/service/preventive_evidence.py"))
        self.assertEqual(HUB_CASES,p["HUB_CASES"])
        self.assertEqual(HUB_REFERENCE,p["HUB_REFERENCE"])
        self.assertEqual(LANES,p["LANES"])

class ComparisonTests(unittest.TestCase):
    def fixture(self):
        return {"schema":"skell-engineering-experiment-v1","hypothesis":"Bound maximum callback time","baseline":"a"*40,"candidate":"b"*40,"environment":"c"*64,"metric":"callback_time","unit":"ns","limit":100,
                "cases":[{"input":str(i)*64,"partition":"reproduction" if i<=2 else "holdout","baseline":120-i,"candidate":90-i} for i in range(1,5)]}
    def test_exact_paired_math(self):
        r=compare_experiment(self.fixture())
        self.assertEqual(r["verdict"],"candidate_supported")
        self.assertEqual(r["partitions"]["holdout"]["mean_reduction"],{"numerator":30,"denominator":1})
        self.assertFalse(r["release_authorized"])
        self.assertEqual(len(r["regression_requirement"]["inputs"]),4)
    def test_rejects_regression_and_preserves_negative(self):
        d=self.fixture();d["cases"][3]["candidate"]=130
        r=compare_experiment(d)
        self.assertEqual(r["verdict"],"hypothesis_not_supported")
        self.assertFalse(r["candidate_within_limit"])
    def test_unreproduced_and_duplicate(self):
        d=self.fixture()
        for c in d["cases"]:c["baseline"]=100
        self.assertFalse(compare_experiment(d)["reproduced"])
        self.assertEqual(compare_experiment(d)["verdict"],"hypothesis_not_supported")
        d["cases"][1]["input"]=d["cases"][0]["input"]
        with self.assertRaises(ReviewError):compare_experiment(d)
