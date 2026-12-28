"""Operator-only direct synthesis execution; oversized investigations remain blocked."""
from browser_preflight import preflight
from hybrid_investigation import investigate
from pathlib import Path

def execute(db_path,request_ids,production_ids,output_path,*,guard,secret,consent,approved_calls,progress=None):
    preview=preflight(db_path,request_ids,production_ids)
    calls=preview["estimated_full_synthesis_workflow_calls"]
    if not preview["strict_extraction_preflight"] or not preview["within_batch_call_limit"] or not calls:
        raise ValueError("Extraction or direct synthesis readiness gate failed")
    if type(approved_calls) is not int or approved_calls!=calls:
        raise ValueError("Explicit approval of current planned workflow count required")
    if Path(output_path).exists():
        raise ValueError("Investigation output already exists")
    guard.reserve(secret,calls,consent)
    return investigate(db_path,request_ids,production_ids,output_path,authorized=True,
                       max_runs=preview["batch_workflow_calls"],enable_synthesis=True,max_group_runs=0,progress=progress)
