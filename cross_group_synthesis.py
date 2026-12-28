"""Bounded cross-group synthesis. Selected evidence never establishes global absence."""
import json
from dify_backend import WorkflowError,packet
from dify_synthesis import SynthesisClient
from source_verification import verify_report_references
from targeted_evidence import retrieve

def synthesize_selected(requests,batches,group_execution,*,authorized=False,client_factory=SynthesisClient,budget=120000):
    if not authorized:
        raise ValueError("Explicit external processing authorization required")
    if not group_execution.get("all_groups_reported"):
        raise ValueError("Complete group reporting required")
    evidence=[e for b in batches for e in b]
    query=" ".join(e.text for e in requests)
    selection=retrieve(query,evidence,budget=budget,request_queries=[e.text for e in requests])
    chosen=selection["evidence"]
    coverage=selection["manifest"]
    payload={"scope":"SELECTED EVIDENCE ONLY; NOT AN EXHAUSTIVE INVESTIGATION. Provide leads only. Do not conclude global absence, fulfillment or legal compliance. Group drafts are unverified and not evidence.",
             "coverage":coverage,"groups":[]}
    if not chosen:
        return {"status":"NO TARGETED EVIDENCE","coverage":coverage,"report":None}
    # Include entire group drafts only, never silently truncate. Refuse if any will not fit.
    for g in group_execution["groups"]:
        if g.get("status")!="succeeded":
            raise ValueError("Unsuccessful group")
        payload["groups"].append({"group":g["group"],"report":g["result"]["report"]})
    if len(json.dumps(payload,ensure_ascii=False))>100000:
        return {"status":"GROUP DRAFTS EXCEED INPUT LIMIT","coverage":coverage,"report":None}
    packet(requests);packet(chosen)
    try:
        result=client_factory(authorized=True).synthesize(requests,chosen,payload)
    except (WorkflowError,ValueError):
        return {"status":"TARGETED SYNTHESIS FAILED","coverage":coverage,"report":None}
    return {"status":"LIMITED CROSS-GROUP DRAFT - NOT GLOBAL FINDINGS","coverage":coverage,
            "report":result["report"],"citation_review":verify_report_references(result["report"],list(requests)+chosen),
            "selected_sources":[{"source_id":e.source_id,"locator":e.locator} for e in chosen],
            "selection_provenance":selection["selection_provenance"],
            "request_identifier_coverage":selection["request_identifier_coverage"],
            "run_id":result.get("run_id")}
