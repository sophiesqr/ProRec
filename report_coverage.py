"""Deterministic coverage appendix; distinguish supplied text from verified review."""
from collections import defaultdict

def build_coverage(ledger):
    m=ledger["manifest"]
    issues=defaultdict(list)
    for x in m.get("extraction_issues",[]):
        issues[x["id"]].append(x)
    sent=defaultdict(set); unresolved=defaultdict(set); batch_issues=defaultdict(list)
    reported=[b for b in ledger["batches"] if b["status"]=="reported"]
    for b in ledger["batches"]:
        target=sent if b["status"]=="reported" else unresolved
        for ref in b["sources"]:
            target[ref["source_id"]].add(ref["locator"])
            if b["status"]!="reported":
                batch_issues[ref["source_id"]].append({"locator":ref["locator"],"reason":b.get("failure_reason") or "Batch did not return a usable report"})
    for ref in m.get("request_sources",[]):
        (sent if reported else unresolved)[ref["source_id"]].add(ref["locator"])
    limited=ledger.get("limited_cross_group_draft") or {}
    selected=defaultdict(set)
    has_limited=bool(limited.get("report"))
    for ref in limited.get("selected_sources",[]):
        selected[ref["source_id"]].add(ref["locator"])
    focused_omissions=defaultdict(set)
    for x in (m.get("focused_selection") or {}).get("omitted_sources",[]):focused_omissions[x["source_id"]].add(x["locator"])
    rows=[]
    for d in m["documents"]:
        i=d["id"]
        included=sent[i]
        excluded={x["locator"] for x in issues[i] if not x.get("included_text")}|unresolved[i]
        review=[{"locator":x["locator"],"reason":x["method"]+" / "+x["status"],
                 "text_in_completed_batch":x["locator"] in included} for x in issues[i]]
        scope_omissions=sorted((included-selected[i] if has_limited else set())|focused_omissions[i]) if d["role"] in ("production","correspondence") else []
        if not included:state="NOT CONSIDERED IN COMPLETED AI BATCHES"
        elif excluded or review or d["status"]!="complete":state="PARTIAL OR FLAGGED EXTRACTION"
        else:state="EXTRACTED TEXT INCLUDED IN COMPLETED AI BATCHES"
        rows.append({"source_id":i,"file":d["path"],"role":d["role"],"extraction_status":d["status"],
            "status":state,"included_unit_count":len(included),
            "excluded_or_unprocessed_locators":sorted(excluded),"review_flags":review,"batch_issues":batch_issues[i],
            "not_in_final_selected_original_evidence":scope_omissions,
            "reason_if_not_considered":("Not selected for focused initial AI review; extracted evidence retained." if focused_omissions[i] and not included else "No successfully analyzed text; extraction or batch unavailable" if not included else "")})
    for name in m.get("unindexed_uploads",[]):
        rejected=m.get("rejected_uploads",{}).get(name)
        rows.append({"source_id":None,"file":name,"role":"not indexed","extraction_status":"rejected before extraction" if rejected else "not indexed",
            "status":"NOT CONSIDERED IN COMPLETED AI BATCHES","included_unit_count":0,
            "excluded_or_unprocessed_locators":[],"review_flags":[],"batch_issues":[],"not_in_final_selected_original_evidence":[],
            "reason_if_not_considered":("Upload rejected before extraction: "+rejected+"; original was not stored or sent to AI." if rejected else "Uploaded file absent from extraction index; pages unknown")})
    return {"documents":rows,"not_considered_files":sum(x["included_unit_count"]==0 for x in rows),
        "partial_or_flagged_files":sum(x["status"]=="PARTIAL OR FLAGGED EXTRACTION" for x in rows),
        "final_selection_limited":has_limited,
        "scope_note":"Included means original extracted text was supplied to a successfully reported AI batch, not that every fact was recognized or verified. Unknown pages cannot be enumerated. Final selected-evidence omissions are distinct from initial batch exclusions."}
