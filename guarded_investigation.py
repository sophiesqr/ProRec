"""Operator-only bounded direct or grouped execution."""
from browser_preflight import preflight
from hybrid_investigation import investigate
from pathlib import Path

def execute(db_path,request_ids,production_ids,output_path,*,guard,secret,consent,approved_calls,progress=None,uploaded_names=None,rejected_uploads=None,revision_context=None,prior_ledger=None,mode="full",matter_context=None,share_context=False,continuation_index=None,current_sources=None,portable_history_warning=None,delivery_groups=None,matter_version=1):
    guard.check(secret,approved_calls,consent)
    from matter_context import validated
    matter_context=validated(matter_context)
    if type(share_context) is not bool:raise ValueError("Invalid context transfer choice")
    preview=preflight(db_path,request_ids,production_ids,uploaded_names=uploaded_names,rejected_uploads=rejected_uploads,matter_context=matter_context if share_context else None)
    if mode not in ("full","focused","batch_only"):raise ValueError("Invalid AI analysis mode")
    if mode=="focused":
        if not preview.get("focused_review") or not preview["usable_evidence_preflight"] or approved_calls!=1:
            raise ValueError("Explicit one-call focused review approval required")
        if Path(output_path).exists():raise ValueError("Investigation output already exists")
        guard.reserve(secret,1,consent)
        return investigate(db_path,request_ids,production_ids,output_path,authorized=True,max_runs=1,focus_mode=True,
            progress=progress,uploaded_names=uploaded_names,rejected_uploads=rejected_uploads,revision_context=revision_context,prior_ledger=prior_ledger,matter_context=matter_context,share_context=share_context,continuation_index=continuation_index,current_sources=current_sources,portable_history_warning=portable_history_warning,delivery_groups=delivery_groups,matter_version=matter_version)
    if mode=="batch_only":
        calls=preview.get("batch_only_workflow_calls")
        if not calls or not preview["usable_evidence_preflight"] or not preview["within_batch_call_limit"]:
            raise ValueError("All-batch review is not ready")
        if type(approved_calls) is not int or approved_calls!=calls:
            raise ValueError("Explicit approval of all planned batch calls required")
        if Path(output_path).exists():raise ValueError("Investigation output already exists")
        guard.reserve(secret,calls,consent)
        return investigate(db_path,request_ids,production_ids,output_path,authorized=True,max_runs=calls,
                           progress=progress,uploaded_names=uploaded_names,rejected_uploads=rejected_uploads,
                           revision_context=revision_context,prior_ledger=prior_ledger,matter_context=matter_context,share_context=share_context,continuation_index=continuation_index,current_sources=current_sources,portable_history_warning=portable_history_warning,delivery_groups=delivery_groups,matter_version=matter_version,batch_only_mode=True)
    calls=preview["maximum_planned_workflow_calls"]
    grouped=not preview["full_evidence_synthesis_fits"]
    large_full=bool(preview.get("large_full_review"))
    if not preview["usable_evidence_preflight"] or not preview["within_batch_call_limit"] or not calls:
        raise ValueError("Extraction or batch readiness gate failed")
    if type(approved_calls) is not int or approved_calls!=calls:
        raise ValueError("Explicit approval of current planned workflow count required")
    if Path(output_path).exists():
        raise ValueError("Investigation output already exists")
    guard.reserve(secret,calls,consent)
    return investigate(db_path,request_ids,production_ids,output_path,authorized=True,
                       max_runs=preview["batch_workflow_calls"],enable_synthesis=True,max_group_runs=preview["batch_workflow_calls"] if grouped and not large_full else 0,progress=progress,enable_targeted=grouped,uploaded_names=uploaded_names,rejected_uploads=rejected_uploads,revision_context=revision_context,prior_ledger=prior_ledger,matter_context=matter_context,share_context=share_context,continuation_index=continuation_index,current_sources=current_sources,portable_history_warning=portable_history_warning,delivery_groups=delivery_groups,matter_version=matter_version,large_full_mode=large_full)
