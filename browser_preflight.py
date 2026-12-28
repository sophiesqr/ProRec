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
    return {"manifest":m,"identifier_index":build_index(p["requests"],p["batches"]),
            "batch_workflow_calls":len(p["batches"]),
            "full_evidence_synthesis_fits":full,
            "within_batch_call_limit":0<len(p["batches"])<=10,
            "external_calls_made":0,
            "warning":"Planning only. No legal findings. External AI execution is not enabled by this endpoint."}
