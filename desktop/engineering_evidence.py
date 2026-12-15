"""Independent read-only engineering evidence review; never release approval."""
from __future__ import annotations
import argparse
import datetime
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile
try:
    from .release_review import github_json,require,exact_hex,positive
    from .engineering_policy import HUB_CASES,HUB_REFERENCE,LANES
except ImportError:
    from release_review import github_json,require,exact_hex,positive
    from engineering_policy import HUB_CASES,HUB_REFERENCE,LANES

HUB="skellyruno/skellyhub"
CORE="skellyruno/skellcore-vst-template"
# Provisioned policy, never accepted from a selected report.
POLICY={
 "hub":(HUB,1497480060,454830268,".github/workflows/build-windows.yml","feature/shared-license-integration","test-and-build","Enforce explicit reliability regression evidence","Skell-Reliability-Evidence","skell-reliability.json"),
 "dsp-linux":(CORE,1424347501,410236838,".github/workflows/skellcore.yml","feature/skell-license-v1","Core native / ubuntu-latest","Require explicit portable DSP regression evidence","Skell-Prevention-DSP-ubuntu-latest","prevention-dsp.json"),
 "dsp-windows":(CORE,1424347501,410236838,".github/workflows/skellcore.yml","feature/skell-license-v1","Core native / windows-latest","Require explicit portable DSP regression evidence","Skell-Prevention-DSP-windows-latest","prevention-dsp.json"),
 "dsp-sanitizers":(CORE,1424347501,410236838,".github/workflows/skellcore.yml","feature/skell-license-v1","Linux ASan + UBSan DSP tests","Require explicit sanitizer regression evidence","Skell-Prevention-Sanitizers","prevention-sanitizers.json"),
 "license-linux":(CORE,1424347501,450909316,".github/workflows/license-qualification.yml","feature/skell-license-v1","native (ubuntu-24.04)","Require explicit native licensing and update regression evidence","Skell-Prevention-License-ubuntu-24.04","prevention-license.json"),
 "license-windows":(CORE,1424347501,450909316,".github/workflows/license-qualification.yml","feature/skell-license-v1","native (windows-2022)","Require explicit native licensing and update regression evidence","Skell-Prevention-License-windows-2022","prevention-license.json"),
}
MAX_ZIP=256*1024
MAX_REPORT=64*1024
def strict_json(raw):
    require(type(raw) is bytes and 0<len(raw)<=MAX_REPORT,"Invalid engineering report size")
    def unique(pairs):
        d={}
        for k,v in pairs:
            require(k not in d,"Duplicate report field");d[k]=v
        return d
    return json.loads(raw.decode("utf-8"),object_pairs_hook=unique)
def stamp(value):
    require(type(value) is str,"Missing CI timestamp")
    d=datetime.datetime.fromisoformat(value.replace("Z","+00:00"))
    require(d.tzinfo is not None,"CI timestamp must have timezone")
    return d.timestamp()
def decode_archive(raw,member):
    require(type(raw) is bytes and 0<len(raw)<=MAX_ZIP,"Invalid evidence archive size")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        require(len(infos)==1 and infos[0].filename==member and not infos[0].is_dir() and 0<infos[0].file_size<=MAX_REPORT,"Unexpected evidence archive contents")
        with z.open(infos[0]) as f: report=f.read(MAX_REPORT+1)
        require(len(report)==infos[0].file_size,"Evidence member length mismatch")
    return report,strict_json(report)
def contract(d,lane,repo,checkout,run,attempt):
    require(type(d) is dict and d.get("repository")==repo and d.get("checkout")==checkout and positive(d.get("run")) and positive(d.get("attempt")) and (d["run"],d["attempt"])==(run,attempt) and d.get("trust")=="unsigned_ci_observation_only" and d.get("all_required_passed") is True,"Evidence identity or outcome mismatch")
    if lane=="hub":
        require(set(d)=={"schema","trust","repository","checkout","run","attempt","reference","cases","all_required_passed"} and d["schema"]=="skell-reliability-evidence-v1" and d["reference"]==HUB_REFERENCE,"Hub policy mismatch")
        require(type(d["cases"]) is dict and set(d["cases"])==set(HUB_CASES),"Hub required cases missing")
        for k,(l,p,ts) in HUB_CASES.items():
            require(d["cases"][k]=={"lane":l,"package":p,"required":list(ts),"missing":[],"status":"passed"},"Hub case mismatch")
        return list(HUB_CASES)
    require(set(d)=={"schema","trust","repository","checkout","run","attempt","lane","required","passed","all_required_passed","release_authorized"} and d["schema"]=="skell-prevention-native-v1" and d["lane"]==lane and d["release_authorized"] is False,"Native policy mismatch")
    require(d["required"]==d["passed"]==list(LANES[lane]),"Native required tests missing")
    return list(LANES[lane])

def inspect_evidence(lane,head,run_id,artifact_id,archive,fetch=github_json):
    """Review actual artifact bytes and fixed GitHub resources. PR merge
    checkout is independently tied to recorded base/head parents. This
    cannot certify the producer's assertions or authorize a release.
    """
    require(type(lane) is str and lane in POLICY and exact_hex(head,40) and positive(run_id) and positive(artifact_id),"Invalid engineering request")
    repo,rid,wid,path,branch,job_name,gate_name,artifact_name,member=POLICY[lane]
    base="/repos/"+repo
    run_path=base+"/actions/runs/"+str(run_id)
    run=fetch(run_path)
    require(run.get("id")==run_id and run.get("head_sha")==head and run.get("workflow_id")==wid and run.get("path")==path and run.get("head_branch")==branch and run.get("status")=="completed" and run.get("conclusion")=="success" and run.get("event")=="pull_request","Unapproved engineering workflow")
    require((run.get("repository") or {}).get("id")==rid and (run.get("head_repository") or {}).get("id")==rid,"Repository identity mismatch")
    attempt=run.get("run_attempt")
    require(positive(attempt),"Invalid workflow attempt")
    # Parse only after binding bytes to the exact Actions artifact metadata.
    a=fetch(base+"/actions/artifacts/"+str(artifact_id))
    ar=a.get("workflow_run") or {}
    require(a.get("id")==artifact_id and a.get("name")==artifact_name and a.get("expired") is False and ar.get("id")==run_id and ar.get("head_sha")==head and ar.get("repository_id")==rid and ar.get("head_repository_id")==rid,"Artifact identity mismatch")
    require(type(archive) is bytes and 0<len(archive)<=MAX_ZIP and a.get("size_in_bytes")==len(archive) and a.get("digest")=="sha256:"+hashlib.sha256(archive).hexdigest(),"Artifact bytes mismatch")
    raw,d=decode_archive(archive,member)
    checkout=d.get("checkout") if type(d) is dict else None
    require(exact_hex(checkout,40),"Exact checkout required")
    prs=run.get("pull_requests")
    require(type(prs) is list and len(prs)==1,"Ambiguous PR identity")
    pr=prs[0];h=pr.get("head") or {};b=pr.get("base") or {}
    require(h.get("sha")==head and h.get("ref")==branch and b.get("ref")=="main" and exact_hex(b.get("sha"),40) and (h.get("repo") or {}).get("id")==rid and (b.get("repo") or {}).get("id")==rid,"Unapproved PR parents")
    merge=fetch(base+"/commits/"+checkout)
    require(merge.get("sha")==checkout and [p.get("sha") for p in merge.get("parents",[])]==[b["sha"],head],"Tested merge parent mismatch")
    jobs=fetch(run_path+"/attempts/"+str(attempt)+"/jobs?per_page=100")
    rows=jobs.get("jobs")
    require(type(rows) is list and jobs.get("total_count")==len(rows)<=100,"Incomplete job list")
    matches=[j for j in rows if j.get("name")==job_name]
    require(len(matches)==1,"Missing or ambiguous qualification job")
    j=matches[0]
    require(j.get("run_id")==run_id and j.get("run_attempt")==attempt and j.get("head_sha")==head and j.get("status")=="completed" and j.get("conclusion")=="success","Qualification job failed")
    gates=[s for s in j.get("steps",[]) if s.get("name")==gate_name]
    require(len(gates)==1 and gates[0].get("status")=="completed" and gates[0].get("conclusion")=="success","Required evidence gate failed")
    require(stamp(gates[0]["completed_at"])<=stamp(a["created_at"])<=stamp(j["completed_at"]),"Artifact outside successful gate/job window")
    required=contract(d,lane,repo,checkout,run_id,attempt)
    require(fetch(run_path)==run,"Run changed during inspection")
    return {"schema":"skell-engineering-observation-v1","trust":"ci_provenance_checked_unsigned",
            "repository":repo,"head":head,"checkout":checkout,"run":run_id,"attempt":attempt,"artifact":artifact_id,
            "archive_sha256":hashlib.sha256(archive).hexdigest(),"report_sha256":hashlib.sha256(raw).hexdigest(),
            "lane":lane,"required":required,"release_authorized":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lane",required=True,choices=POLICY)
    p.add_argument("--head",required=True)
    p.add_argument("--run",required=True,type=int)
    p.add_argument("--artifact",required=True,type=int)
    p.add_argument("--archive",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    with a.archive.open("rb") as f: raw=f.read(MAX_ZIP+1)
    result=inspect_evidence(a.lane,a.head,a.run,a.artifact,raw)
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,sort_keys=True,indent=2)
    print("CI provenance checked; no release authorization")
if __name__=="__main__":main()
