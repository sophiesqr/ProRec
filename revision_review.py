"""Compare successive model reconciliation drafts without inferring request closure."""
from report_focus import model_tables,table_kind
from collections import defaultdict
import re

def reconciliation(ledger):
    if not ledger:return {}
    draft=ledger.get("global_report_candidate") or (ledger.get("limited_cross_group_draft") or {}).get("report")
    if not draft:return {}
    result=defaultdict(list)
    for _,_,header,rows in model_tables(draft):
        if table_kind(header)!="reconciliation":continue
        low=[x.casefold() for x in header]
        def col(*terms):
            return next((i for i,h in enumerate(low) if any(t in h for t in terms)),None)
        ri=col("requested records","requested record","request scope");si=col("status");ci=col("supporting evidence","source citation")
        if ri is None or si is None:continue
        for _,row in rows:
            key=" ".join(re.sub(r"[*`]", "",row[ri]).casefold().split())
            if not key:continue
            result[key].append({"request_item":row[0],"requested":row[ri],"status":row[si],"citations":row[ci] if ci is not None else ""})
    return result

def revision_review(context,prior,current):
    inherited=set(context.get("inherited_files",{}))
    current_docs=current.get("manifest",{}).get("documents",[])
    added=[d["path"] for d in current_docs if d["path"] not in inherited]
    prev=reconciliation(prior or {});new=reconciliation(current)
    changes=[];unchanged=0;matched=0
    for key in sorted(prev.keys()&new.keys()):
        if len(prev[key])!=1 or len(new[key])!=1:continue # identical wording repeated in separate requests is ambiguous.
        a,b=prev[key][0],new[key][0];matched+=1
        if a["status"].strip().casefold()==b["status"].strip().casefold():unchanged+=1;continue
        changes.append({"requested":b["requested"],"old_item":a["request_item"],"new_item":b["request_item"],
                        "old_status":a["status"],"new_status":b["status"],"old_citations":a["citations"],"new_citations":b["citations"]})
    return {"parent_id":context.get("parent_id"),"inherited_file_count":len(inherited),"added_files":added,
            "prior_draft_available":bool(prev),"current_draft_available":bool(new),"exact_request_matches":matched,"unchanged_statuses":unchanged,
            "changes":changes,"unmatched_current_requests":sum(len(rows) for rows in new.values())-matched,
            "scope":"Comparison of unverified model labels for uniquely matching exact request wording only. New, altered or ambiguous request wording may not match. A changed or unchanged label does not prove fulfillment, absence or closure. Compare both source records and coverage."}
