"""Read-only browser preparation. No external transfer or model calls."""
from evidence_batching import load_units,plan
from global_evidence_index import build_index
from dify_backend import packet

def inventory(db_path):
    docs,rows=load_units(db_path)
    counts={}
    for i,_,_,_ in rows: counts[i]=counts.get(i,0)+1
    return [{"id":i,"path":p,"status":s,"eligible_units":counts.get(i,0)} for i,p,s in docs]

def preflight(db_path,request_ids,production_ids,*,uploaded_names=None,rejected_uploads=None,matter_context=None):
    p=plan(db_path,request_ids,production_ids,uploaded_names=uploaded_names,rejected_uploads=rejected_uploads,matter_context=matter_context)
    m=p["manifest"]
    try:
        packet([e for b in p["batches"] for e in b])
        full=True
    except ValueError:
        full=False
    eligible=bool(p["batches"]) and not m["unassigned_ids"] and not m["production_ids_without_text"] and not m["request_ids_without_text"] and not m["unindexed_uploads"] and not m["extraction_issues"] and all(d["status"]=="complete" for d in m["documents"])
    n=len(p["batches"])
    large_full=10<n<=29
    focused=None
    if n>1 and not m["unassigned_ids"]:
        from focused_selection import focused_plan
        fp=focused_plan(p)
        if fp:
            f=fp["focus_selection"]
            focused={k:f[k] for k in ("selected_units","total_units","omitted_units","selected_files","total_production_files","scope")}
            focused["approved_calls"]=1
    return {"focused_review":focused,"batch_only_workflow_calls":n if 1<n<=29 and not m["unassigned_ids"] else None,"analysis_mode":"direct" if full else "all batches reviewed; one limited final synthesis" if large_full else "grouped with limited cross-group draft",
            "large_full_review":large_full,
            "maximum_planned_workflow_calls":(n+int(n>1)) if full else (n+1 if large_full else 2*n+1),
            "manifest":m,"strict_extraction_preflight":eligible,"usable_evidence_preflight":bool(p["batches"]) and not m["unassigned_ids"],"extraction_gate_explanation":"Analysis may proceed with usable text despite extraction flags. Excluded files, pages and unresolved portions will be listed separately. No usable request or production evidence cannot support reconciliation.",
            "estimated_full_synthesis_workflow_calls":len(p["batches"])+int(len(p["batches"])>1) if full else None,"identifier_index":build_index(p["requests"],p["batches"]),
            "batch_workflow_calls":len(p["batches"]),
            "full_evidence_synthesis_fits":full,
            "within_batch_call_limit":0<len(p["batches"])<=29,
            "external_calls_made":0,
            "execution_enabled":False,
            "warning":"Planning only. No legal findings. External AI execution is not enabled by this endpoint."}
