"""Operator-only bounded direct or grouped execution."""
from browser_preflight import preflight
from hybrid_investigation import investigate
from pathlib import Path

def execute(db_path,request_ids,production_ids,output_path,*,guard,secret,consent,approved_calls,progress=None,uploaded_names=None,revision_context=None,prior_ledger=None):
    guard.check(secret,approved_calls,consent)
    preview=preflight(db_path,request_ids,production_ids,uploaded_names=uploaded_names)
    calls=preview["maximum_planned_workflow_calls"]
    grouped=not preview["full_evidence_synthesis_fits"]
    if not preview["usable_evidence_preflight"] or not preview["within_batch_call_limit"] or not calls:
        raise ValueError("Extraction or batch readiness gate failed")
    if type(approved_calls) is not int or approved_calls!=calls:
        raise ValueError("Explicit approval of current planned workflow count required")
    if Path(output_path).exists():
        raise ValueError("Investigation output already exists")
    guard.reserve(secret,calls,consent)
    return investigate(db_path,request_ids,production_ids,output_path,authorized=True,
                       max_runs=preview["batch_workflow_calls"],enable_synthesis=True,max_group_runs=preview["batch_workflow_calls"] if grouped else 0,progress=progress,enable_targeted=grouped,uploaded_names=uploaded_names,revision_context=revision_context,prior_ledger=prior_ledger)
