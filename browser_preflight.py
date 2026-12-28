"""Read-only browser preparation. No external transfer or model calls."""
from evidence_batching import load_units,plan
from global_evidence_index import build_index
from dify_backend import packet

def inventory(db_path):
    docs,rows=load_units(db_path)
    counts={}
    for i,_,_,_ in rows: counts[i]=counts.get(i,0)+1
    return [{"id":i,"path":p,"status":s,"eligible_units":counts.get(i,0)} for i,p,s in docs]

def preflight(db_path,request_ids,production_ids):
    p=plan(db_path,request_ids,production_ids)
    m=p["manifest"]
    try:
        packet([e for b in p["batches"] for e in b])
        full=True
    except ValueError:
        full=False
    eligible=bool(p["batches"]) and not m["unassigned_ids"] and not m["production_ids_without_text"] and not m["extraction_issues"] and all(d["status"]=="complete" for d in m["documents"])
    n=len(p["batches"])
    return {"analysis_mode":"direct" if full else "grouped with limited cross-group draft",
            "maximum_planned_workflow_calls":(n+int(n>1)) if full else (2*n+1),
            "manifest":m,"strict_extraction_preflight":eligible,"extraction_gate_explanation":"AI execution requires complete extraction and no unresolved extraction units. OCR, deferred image content, format coverage and other review flags require separate resolution; offline planning remains available.",
            "estimated_full_synthesis_workflow_calls":len(p["batches"])+int(len(p["batches"])>1) if full else None,"identifier_index":build_index(p["requests"],p["batches"]),
            "batch_workflow_calls":len(p["batches"]),
            "full_evidence_synthesis_fits":full,
            "within_batch_call_limit":0<len(p["batches"])<=10,
            "external_calls_made":0,
            "execution_enabled":False,
            "warning":"Planning only. No legal findings. External AI execution is not enabled by this endpoint."}
