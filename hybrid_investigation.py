"""Explicit bounded investigation runner with optional full-evidence synthesis."""
from evidence_batching import plan
from cross_batch import fingerprint,reconcile_ledger,save_ledger
from dify_backend import BatchValidationError,DifyClient,WorkflowError,packet
from dify_synthesis import SynthesisClient

def investigate(db_path,request_ids,production_ids,output_path,*,authorized=False,max_runs=1,budget=120000,enable_synthesis=False,max_group_runs=0,progress=None,enable_targeted=False,uploaded_names=None,rejected_uploads=None,revision_context=None,prior_ledger=None,focus_mode=False,large_full_mode=False,batch_only_mode=False,matter_context=None,share_context=False,continuation_index=None,current_sources=None,portable_history_warning=None,delivery_groups=None,matter_version=1):
    from matter_context import validated
    matter_context=validated(matter_context)
    if type(share_context) is not bool:raise ValueError("Invalid context transfer choice")
    p=plan(db_path,request_ids,production_ids,budget=budget,uploaded_names=uploaded_names,rejected_uploads=rejected_uploads,matter_context=matter_context if share_context else None)
    if not p["batches"]: raise ValueError("No eligible production evidence")
    original_batches=p["batches"]
    if focus_mode:
        from focused_selection import focused_plan
        p=focused_plan(p)
        if p is None:raise ValueError("No eligible selected evidence")
    if len(p["batches"])>max_runs: raise ValueError("Planned batches exceed authorized run allowance; no calls made")
    from pathlib import Path
    if Path(output_path).exists(): raise FileExistsError(output_path)
    if type(max_group_runs) is not int or not 0<=max_group_runs<=10: raise ValueError("Group allowance must be 0-10")
    synthesis=None
    grouped=False
    if enable_synthesis and len(p["batches"])>1:
        # Refuse oversized global evidence before incurring batch charges.
        try:
            packet([e for b in p["batches"] for e in b])
        except ValueError:
            if not max_group_runs and not large_full_mode: raise
            grouped=True
        if not grouped: synthesis=SynthesisClient(authorized=authorized)
        else: SynthesisClient(authorized=authorized)
    client=DifyClient(authorized=authorized,max_runs=max_runs)
    def notify(stage,completed=0):
        if progress is not None: progress({"stage":stage,"completed_batches":completed,"total_batches":len(p["batches"])})
    results=[]
    notify("batch analysis")
    for b in p["batches"]:
        key=fingerprint(b)
        try:
            results.append(dict(client.reconcile(p["requests"],b),batch_id=key,status="succeeded"))
            notify("batch analysis",sum(r["status"]=="succeeded" for r in results))
        except BatchValidationError:
            # The remote call completed; do not retry it. Continue other already-authorized batches.
            results.append({"batch_id":key,"status":"failed","failure_reason":"Completed workflow report failed structural validation"})
        except WorkflowError:
            # Transport, authorization, quota, or unknown remote outcomes remain fail-closed.
            results.append({"batch_id":key,"status":"failed","failure_reason":"Workflow failed or remote outcome unknown; execution stopped without retry"})
            break
    notify("reconciliation",sum(r["status"]=="succeeded" for r in results))
    ledger=reconcile_ledger(p,results)
    from investigation_protocol import PROTOCOL_VERSION
    ledger["investigative_protocol_version"]=PROTOCOL_VERSION
    source_names={d["id"]:d["path"] for d in ledger["manifest"]["documents"]}
    from global_evidence_index import build_index
    ledger["global_report_candidate"]=None
    if focus_mode and ledger["all_planned_batches_reported"]:
        from source_verification import verify_report_references
        selection=p["focus_selection"]
        ledger["limited_cross_group_draft"]={"status":"FOCUSED INITIAL REVIEW - NOT GLOBAL FINDINGS","focused_initial_review":True,"coverage":selection,
              "report":results[0]["report"],"selected_sources":selection["selected_sources"],
              "citation_review":verify_report_references(results[0]["report"],p["requests"]+p["batches"][0],source_names)}
        ledger["global_status"]="FOCUSED INITIAL REVIEW — SELECTED EVIDENCE ONLY; NOT GLOBAL FINDINGS"
    elif len(p["batches"])==1 and ledger["all_planned_batches_reported"]:
        ledger["global_report_candidate"]=results[0]["report"]
        ledger["global_status"]="SINGLE BATCH DRAFT - SOURCE AND FACTUAL REVIEW REQUIRED"
    elif grouped and large_full_mode and ledger["all_planned_batches_reported"]:
        # Preserve every completed batch draft. Treat each as unverified context for
        # one bounded selected-evidence synthesis, avoiding another paid group pass.
        from cross_group_synthesis import synthesize_selected
        group_execution={"groups":[{"group":i,"status":"succeeded","result":{"report":b["report"]}}
                                    for i,b in enumerate(ledger["batches"],1)],"all_groups_reported":True,
                         "planned_groups":len(ledger["batches"]),"scope":"Each group is an original completed batch draft; no separate group model calls made."}
        ledger["group_execution"]=group_execution
        try:
            notify("limited cross-group synthesis",len(results))
            ledger["limited_cross_group_draft"]=synthesize_selected(p["requests"],p["batches"],group_execution,authorized=authorized,source_names=source_names)
            ledger["global_status"]="ALL BATCHES REVIEWED — FINAL SYNTHESIS LIMITED TO SELECTED ORIGINAL EVIDENCE"
        except (ValueError,WorkflowError):
            ledger["global_status"]="ALL BATCHES REVIEWED — FINAL SYNTHESIS BLOCKED; BATCH-LOCAL FINDINGS ONLY"
    elif grouped and ledger["all_planned_batches_reported"]:
        from hierarchical_execution import execute_groups
        try:
            ledger["group_execution"]=execute_groups(p["requests"],p["batches"],results,authorized=authorized,max_group_runs=max_group_runs,source_names=source_names)
            ledger["global_status"]=ledger["group_execution"]["global_status"]
            if enable_targeted and ledger["group_execution"]["all_groups_reported"]:
                from cross_group_synthesis import synthesize_selected
                notify("limited cross-group synthesis",len(results))
                ledger["limited_cross_group_draft"]=synthesize_selected(p["requests"],p["batches"],ledger["group_execution"],authorized=authorized,source_names=source_names)
                ledger["global_status"]="GROUPS REVIEWED - EXHAUSTIVE GLOBAL SYNTHESIS NOT ESTABLISHED"
        except (ValueError,WorkflowError):
            ledger["global_status"]="GROUP EXECUTION BLOCKED - NO GLOBAL ABSENCE FINDINGS"
    elif synthesis is not None and ledger["all_planned_batches_reported"]:
        try:
            result=synthesis.synthesize(p["requests"],[e for b in p["batches"] for e in b],ledger)
            ledger["global_report_candidate"]=result["report"]
            ledger["synthesis_diagnostics"]={k:v for k,v in result.items() if k!="report"}
            ledger["global_status"]="SYNTHESIS DRAFT - SOURCE AND FACTUAL REVIEW REQUIRED"
        except (WorkflowError,ValueError):
            ledger["global_status"]="SYNTHESIS FAILED OR INPUT LIMIT EXCEEDED - NO GLOBAL ABSENCE FINDINGS"
    else:
        ledger["global_status"]="GLOBAL SYNTHESIS REQUIRED - NO GLOBAL ABSENCE FINDINGS"
    if ledger["global_report_candidate"] and not ledger["strict_extraction_coverage_gate"]:
        ledger["global_status"]="AVAILABLE-EVIDENCE DRAFT - EXTRACTION INCOMPLETE; NO EXHAUSTIVE CONCLUSIONS"
    if not ledger["global_report_candidate"] and not (ledger.get("limited_cross_group_draft") or {}).get("report"):
        parts=[f"## Batch {i} — batch-local draft only\n"+b["report"] for i,b in enumerate(ledger["batches"],1) if b["status"]=="reported"]
        ledger["fallback_report"]="\n\n".join(parts) if parts else "No AI batch completed. Review the coverage appendix and extraction findings; no AI reconciliation conclusions are available."
        ledger["global_status"]="BATCH-LOCAL DRAFTS ONLY - NO CONSOLIDATED FINDINGS" if parts else "NO SUCCESSFUL AI BATCH - COVERAGE ONLY"
        if batch_only_mode:
            ledger["batch_only_review"]={"planned_batches":len(p["batches"]),"reported_batches":sum(b["status"]=="reported" for b in ledger["batches"]),"production_units":p["manifest"]["production_units"],
                "reported_units":sum(len(b["sources"]) for b in ledger["batches"] if b["status"]=="reported"),
                "scope":"All-batch reading provides separate model drafts, not an AI cross-batch synthesis. Model statements about absence or fulfillment apply only to their own batch. Compare findings and original sources across batches; no global absence conclusion."}
            if ledger["all_planned_batches_reported"]:
                ledger["global_status"]="ALL PLANNED BATCHES REPORTED — NO CONSOLIDATED FINDINGS"
    from source_verification import verify_report_references
    # Check each draft only against the evidence actually sent to that individual batch.
    for b,evidence in zip(ledger["batches"],p["batches"]):
        if b["status"]=="reported":
            b["citation_review"]=verify_report_references(b["report"],p["requests"]+evidence,source_names)
    if ledger.get("fallback_report"):
        refs=[]
        reviews=[b["citation_review"] for b in ledger["batches"] if "citation_review" in b]
        for i,b in enumerate(ledger["batches"],1):
            refs.extend(dict(ref,batch=i) for ref in b.get("citation_review",{}).get("references",[]))
        ledger["fallback_citation_review"]={"references":refs,"count":len(refs),
            "unresolved":sum(ref["status"]!="LOCATOR FOUND" for ref in refs),
            "status":"LOCATORS FOUND" if reviews and all(r["status"]=="LOCATORS FOUND" for r in reviews) else "REVIEW REQUIRED",
            "limitation":"Each citation was checked against its own batch and request evidence only."}
    from report_coverage import build_coverage
    ledger["report_coverage"]=build_coverage(ledger)
    notify("source verification",sum(r["status"]=="succeeded" for r in results))
    if ledger["global_report_candidate"]:
        from source_verification import verify_report_references
        ledger["citation_review"]=verify_report_references(ledger["global_report_candidate"],p["requests"]+[e for b in p["batches"] for e in b],source_names)
    ledger["cross_batch_identifier_index"]=build_index(p["requests"],original_batches)
    from report_consistency import review_statuses
    primary_draft=ledger.get("global_report_candidate") or (ledger.get("limited_cross_group_draft") or {}).get("report")
    ledger["status_consistency_review"]=review_statuses(primary_draft)
    from request_item_review import numbered_request_review
    ledger["request_item_review"]=numbered_request_review(p["requests"],primary_draft,[e for b in original_batches for e in b],source_names,[(f"Batch {i}",b["report"]) for i,b in enumerate(ledger["batches"],1) if b.get("report")] if batch_only_mode else ())
    from production_gaps import production_gaps
    ledger["production_gap_review"]=production_gaps(primary_draft,limited=not bool(ledger["global_report_candidate"]) or not ledger["strict_extraction_coverage_gate"])
    from local_evidence_review import collect_screens
    ledger.update(collect_screens(db_path,p["requests"],[e for b in original_batches for e in b],ledger["manifest"]))
    if focus_mode:ledger["local_screening_scope"]="Deterministic date, financial register, identifier, discovery and issue-spotting summaries screen all locally extracted usable units, including units omitted from the focused AI pass. They are review candidates, not model-verified findings."
    from report_focus import focus_draft,is_large
    display_draft=primary_draft or ledger.get("fallback_report")
    if batch_only_mode:
        from batch_comparison import compare,summary_text
        comparison=compare(ledger);ledger["batch_comparison_review"]=comparison
        ledger["request_item_review"]["observed_batch_rows"]=comparison["model_rows"]
        ledger["request_item_review"]["comparison_item_groups"]=len(comparison["groups"])
        if comparison["groups"]:
            ledger["batch_comparison_display"]=summary_text(comparison)
        from batch_review_report import build
        package=build(ledger)
        ledger["batch_review_package"]=package
        ledger["production_gap_review"]=package["gap_review"]
        display_draft=package["draft"]

    if not ledger.get("batch_review_package") and (batch_only_mode or (ledger.get("limited_cross_group_draft") or {}).get("report") or ledger.get("strict_extraction_coverage_gate") is False):
        from ai_report_export import qualify_limited_display
        from report_consistency import qualify_statuses
        display_draft=qualify_limited_display(qualify_statuses(display_draft or "",ledger["status_consistency_review"]))
        ledger["qualified_display_draft"]=display_draft
    if ledger.get("batch_review_package"):
        ledger["focused_display_draft"]=display_draft
        ledger["focused_report_review"]={"scope":ledger["batch_review_package"]["scope"],"batch_review":True}
    elif is_large(ledger,display_draft):
        projection=focus_draft(display_draft,ledger["manifest"]["documents"])
        ledger["focused_display_draft"]=projection["draft"]
        ledger["focused_report_review"]={k:v for k,v in projection.items() if k!="draft"}
    if revision_context:
        from revision_review import revision_review
        ledger["revision_review"]=revision_review(revision_context,prior_ledger,ledger)
    if matter_context:
        ledger["matter_context"]={"fields":matter_context,"scope":"User-provided context; not independently verified documentary evidence.","included_in_authorized_ai_context":share_context}
    if continuation_index:
        from matter_index import compare
        ledger["portable_continuation"]=compare(continuation_index,current_sources,ledger)
    if portable_history_warning:ledger["portable_history_warning"]=portable_history_warning
    from delivery_register import review as review_delivery
    delivery=review_delivery(delivery_groups or [],continuation_index,matter_version)
    if delivery["rows"]:ledger["delivery_register"]=delivery
    # Presentation only. Keep original drafts and all source/check data intact.
    from ai_report_export import report_text,compact_review_appendices
    try:ledger["structured_display_draft"]=compact_review_appendices(report_text(ledger))
    except ValueError:ledger["structured_display_warning"]="The seven-section export exceeds the display limit. Use the retained original drafts, workbook and ledger."
    save_ledger(output_path,ledger)
    return ledger
