"""Bounded group execution; group drafts are never promoted to global findings."""
from hierarchical_planning import plan_groups
from dify_backend import WorkflowError,packet
from dify_synthesis import SynthesisClient
from source_verification import verify_report_references
import json

def execute_groups(requests,batches,results,*,authorized=False,max_group_runs=1,budget=120000,client_factory=SynthesisClient,source_names=None):
    if not authorized: raise ValueError("Explicit external transfer and charge authorization required")
    if type(max_group_runs) is not int or not 1<=max_group_runs<=10: raise ValueError("Group allowance must be 1-10")
    packet(requests,request=True)
    p=plan_groups(batches,results,budget=budget)
    if p["group_count"]>max_group_runs: raise ValueError("Group count exceeds allowance; no calls made")
    payloads=[]
    for g in p["groups"]:
        payload={"batches":g["findings"]["batches"],"coverage":{"scope":"GROUP ONLY; other investigation evidence excluded","global_completeness":False}}
        if len(json.dumps(payload,ensure_ascii=False))>100000: raise ValueError("Group payload exceeds limit; no calls made")
        payloads.append(payload)
    drafts=[]
    for i,(g,payload) in enumerate(zip(p["groups"],payloads),1):
        try:
            result=client_factory(authorized=True).synthesize(requests,g["evidence"],payload)
            drafts.append({"group":i,"status":"succeeded","result":result,"citation_review":verify_report_references(result["report"],list(requests)+g["evidence"],source_names)})
        except (WorkflowError,ValueError):
            drafts.append({"group":i,"status":"failed"})
            break
    return {"groups":drafts,"planned_groups":p["group_count"],"all_groups_reported":len(drafts)==p["group_count"] and all(d["status"]=="succeeded" for d in drafts),"global_report_candidate":None,"global_status":"NOT ASSESSED - CROSS-GROUP RECONCILIATION REQUIRED"}
