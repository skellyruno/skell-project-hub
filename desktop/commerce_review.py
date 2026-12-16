"""Read an explicitly selected private commerce report. No server/DB access or authority."""
import argparse
import json
import time
from pathlib import Path

SCHEMA="skell-commerce-health-v1"
TABLES=set("customer catalog purchase payment_event ownership ownership_source activation referral_credit credit_spend stripe_intent stripe_inbox release_asset signed_release free_signed_release release_authorization release_withdrawal".split())
CHECKS=set("paid_missing_event refund_missing_event payment_mismatch claimed_purchase_missing_grant invalid_purchase_grant ownership_without_source orphan_activation invalid_referral_credit invalid_credit_spend paid_release_without_authorization free_release_without_authorization withdrawn_release_enabled inbox_review expired_worker_lease foreign_key_violations database_integrity".split())
METRICS=set("customers paid_orders refunded_orders pending_orders unclaimed_paid_orders pending_without_intent captured_net_usd_cents active_devices enabled_paid_releases enabled_free_releases inbox_pending inbox_processing".split())
FIELDS={"schema","observed_at","state","missing_tables","checks","metrics","release_authorized"}
MAX_BYTES=8192

class ReportError(ValueError): pass

def require(ok):
    if not ok: raise ReportError("Invalid or unsupported commerce report")

def unique(items):
    result={}
    for k,v in items:
        require(k not in result)
        result[k]=v
    return result

def bounded_counts(value,keys):
    return type(value) is dict and set(value)==keys and all(type(n) is int and 0<=n<=2**63-1 for n in value.values())

def read_report(path, *, now=None):
    """Freshness is advisory. Source is unsigned; do not use this for authorization."""
    now=int(time.time()) if now is None else now
    p=Path(path)
    require(p.is_file() and not p.is_symlink())
    try:
        with p.open("rb") as f: raw=f.read(MAX_BYTES+1)
        require(0<len(raw)<=MAX_BYTES)
        d=json.loads(raw.decode("utf-8"),object_pairs_hook=unique)
    except (OSError,UnicodeError,ValueError,RecursionError):
        raise ReportError("Unreadable commerce report") from None
    require(type(d) is dict and set(d)==FIELDS and d["schema"]==SCHEMA and d["release_authorized"] is False)
    require(type(d["observed_at"]) is int and 0<=d["observed_at"]<=now)
    require(type(d["missing_tables"]) is list and all(type(t) is str and t in TABLES for t in d["missing_tables"]))
    require(d["missing_tables"]==sorted(set(d["missing_tables"])))
    if d["state"]=="incomplete":
        require(bool(d["missing_tables"]) and d["checks"]=={} and d["metrics"]=={})
    else:
        require(not d["missing_tables"] and bounded_counts(d["checks"],CHECKS) and bounded_counts(d["metrics"],METRICS))
        require(d["state"]==("review" if any(d["checks"].values()) else "no_local_findings"))
        m=d["metrics"]
        require(m["unclaimed_paid_orders"]<=m["paid_orders"] and m["pending_without_intent"]<=m["pending_orders"])
    age=now-d["observed_at"]
    return {"schema":"skell-project-commerce-review-v1","source":"unsigned_local_report","age_seconds":age,
            "fresh":age<=900,"status":d["state"] if age<=900 else "stale",
            "missing_tables":d["missing_tables"],"findings":{k:v for k,v in d["checks"].items() if v},
            "metrics":d["metrics"],"release_authorized":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report",type=Path)
    args=parser.parse_args()
    try: r=read_report(args.report)
    except ReportError: parser.exit(2,"Report rejected; no state changed.\n")
    print(json.dumps(r,sort_keys=True,separators=(",",":")))
    return 0 if r["status"]=="no_local_findings" else 1

if __name__=="__main__": raise SystemExit(main())
