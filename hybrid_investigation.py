"""Explicit bounded investigation runner. Single-batch global report only until synthesis is validated."""
from evidence_batching import plan
from cross_batch import fingerprint,reconcile_ledger,save_ledger
from dify_backend import DifyClient,WorkflowError

def investigate(db_path,request_ids,production_ids,output_path,*,authorized=False,max_runs=1,budget=120000):
    p=plan(db_path,request_ids,production_ids,budget=budget)
    if not p["batches"]: raise ValueError("No eligible production evidence")
    if len(p["batches"])>max_runs: raise ValueError("Planned batches exceed authorized run allowance; no calls made")
    from pathlib import Path
    if Path(output_path).exists(): raise FileExistsError(output_path)
    client=DifyClient(authorized=authorized,max_runs=max_runs)
    results=[]
    for b in p["batches"]:
        key=fingerprint(b)
        try:
            results.append(dict(client.reconcile(p["requests"],b),batch_id=key,status="succeeded"))
        except WorkflowError:
            results.append({"batch_id":key,"status":"failed"})
            break
    ledger=reconcile_ledger(p,results)
    ledger["global_report_candidate"]=None
    if len(p["batches"])==1 and ledger["strict_extraction_coverage_gate"]:
        ledger["global_report_candidate"]=results[0]["report"]
        ledger["global_status"]="SINGLE BATCH DRAFT - SOURCE AND FACTUAL REVIEW REQUIRED"
    else:
        ledger["global_status"]="GLOBAL SYNTHESIS REQUIRED - NO GLOBAL ABSENCE FINDINGS"
    save_ledger(output_path,ledger)
    return ledger
