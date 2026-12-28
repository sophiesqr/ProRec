"""Offline synthesis group planning. No API calls or evidence truncation."""
import json
from dify_backend import packet,MAX_BYTES

def plan_groups(batches,results,*,budget=MAX_BYTES,findings_limit=100000):
    from cross_batch import fingerprint
    if not 1000<=budget<=MAX_BYTES or not 1000<=findings_limit<=100000:
        raise ValueError("Invalid synthesis limits")
    keys=[fingerprint(b) for b in batches]
    if len(set(keys))!=len(keys): raise ValueError("Duplicate batch fingerprints")
    by_id={}
    for r in results:
        key=r["batch_id"]
        if key not in keys or key in by_id: raise ValueError("Unknown or duplicate result")
        if r.get("status")!="succeeded" or not isinstance(r.get("report"),str) or not r["report"].strip():
            raise ValueError("Incomplete batch result")
        by_id[key]=r
    if set(keys)!=set(by_id): raise ValueError("Missing batch results")
    groups=[]; units=[]; findings=[]
    def fits(u,f):
        try: return len(packet(u))<=budget and len(json.dumps({"batches":f},ensure_ascii=False))<=findings_limit
        except ValueError: return False
    def emit():
        groups.append({"evidence":list(units),"findings":{"batches":list(findings)},"scope":"Group only; not investigation-wide completeness"})
    for b,key in zip(batches,keys):
        f={"batch_id":key,"report":by_id[key]["report"]}
        if not fits(b,[f]): raise ValueError("Individual batch exceeds synthesis group limits")
        if units and not fits(units+list(b),findings+[f]):
            emit(); units=[]; findings=[]
        units.extend(b); findings.append(f)
    if units: emit()
    return {"groups":groups,"batch_count":len(keys),"group_count":len(groups),"global_status":"NOT ASSESSED","planned_group_calls":len(groups),"warning":"Group synthesis is not global synthesis. Cross-group evidence relationships remain unresolved."}
