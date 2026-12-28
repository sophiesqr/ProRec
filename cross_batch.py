"""Offline cross-batch ledger. Never promotes local absence to global absence."""
import hashlib, json
from pathlib import Path

def fingerprint(batch):
    return hashlib.sha256(json.dumps([[e.source_id,e.locator,e.text] for e in batch],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def reconcile_ledger(plan, results):
    batches=plan["batches"]
    expected={fingerprint(b):b for b in batches}
    if len(expected)!=len(batches): raise ValueError("Duplicate batch fingerprints")
    indexed={}
    for result in results:
        key=result.get("batch_id")
        if key not in expected or key in indexed: raise ValueError("Unknown or duplicate batch result")
        indexed[key]=result
    entries=[]
    for key,batch in expected.items():
        result=indexed.get(key,{})
        report=result.get("report")
        ok=result.get("status")=="succeeded" and isinstance(report,str) and bool(report.strip())
        entries.append({"batch_id":key,"status":"reported" if ok else "unresolved",
            "sources":[{"source_id":e.source_id,"locator":e.locator} for e in batch],
            "report":report if ok else None,"run_id":result.get("run_id"),
            "failure_reason":None if ok else result.get("failure_reason","Batch not attempted or no usable report"),
            "total_tokens":result.get("total_tokens"),
            "warning":"Batch-local findings only. Absence, fulfillment and compliance conclusions are not global findings."})
    manifest=plan["manifest"]
    coverage_complete=(bool(entries) and all(e["status"]=="reported" for e in entries)
        and manifest["planned_units"]==manifest["production_units"]
        and not manifest["production_ids_without_text"] and not manifest["unassigned_ids"]
        and not manifest.get("extraction_issues") and not manifest.get("request_ids_without_text") and not manifest.get("unindexed_uploads")
        and all(d["status"]=="complete" for d in manifest["documents"]))
    return {"manifest":manifest,"batches":entries,"all_planned_batches_reported":bool(entries) and all(e["status"]=="reported" for e in entries),
        "strict_extraction_coverage_gate":coverage_complete,
        "global_findings":None,"global_status":"NOT ASSESSED",
        "warning":"Even complete batch reporting does not establish fulfillment or absence. Independent source-grounded synthesis is required."}

def save_ledger(path,ledger):
    with Path(path).open("x",encoding="utf-8") as f: json.dump(ledger,f,ensure_ascii=False,indent=2)
