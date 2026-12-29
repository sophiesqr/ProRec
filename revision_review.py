"""Compare successive draft revisions; preserve historical evidence and uncertainty."""
from report_focus import model_tables,table_kind
from collections import defaultdict,Counter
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

ANCHOR_SCOPE=("Comparison of exact original request anchors across saved revisions, including batch-only drafts. "
              "An anchor is a source ID, exact locator, original item marker and excerpt; ambiguous anchors are not matched. "
              "Changes concern draft labels, cited evidence candidates and local mapping only, not verified legal or production findings. "
              "A newly indexed file is not necessarily a new delivery. A later candidate does not establish timely fulfillment. "
              "Historical drafts remain separate; no changed or unchanged label proves closure.")

def anchored_snapshot(ledger):
    """Use only existing exact source/item links; never guess from wording."""
    if not isinstance(ledger,dict):return {}
    inventory=(ledger.get("request_item_review") or {}).get("items",[])
    counts=Counter((r.get("source_id"),r.get("locator"),str(r.get("marker")),r.get("text")) for r in inventory if r.get("item_role_hint")=="request item candidate")
    matrices=(ledger.get("batch_review_package") or {}).get("request_matrix",[])
    mat={(r.get("source_id"),r.get("locator"),str(r.get("marker")),r.get("text")):r for r in matrices}
    draft=ledger.get("global_report_candidate") or (ledger.get("limited_cross_group_draft") or {}).get("report")
    rows={};n=0
    for _,_,header,entries in model_tables(draft):
        if table_kind(header)!="reconciliation":continue
        for body,cells in entries:
            n+=1
            status=next((v for h,v in zip(header,cells) if "status" in h.casefold()),"")
            rows[n]=(status,body)
    out={}
    for r in inventory:
        if r.get("item_role_hint")!="request item candidate":continue
        key=(r.get("source_id"),r.get("locator"),str(r.get("marker")),r.get("text"))
        if counts[key]!=1 or not all(key):continue
        labels=set();refs=set();raw=set()
        if key in mat:
            for row in mat[key].get("linked_rows",[]):
                labels.add(row.get("qualified_label") or row.get("status") or "Review required")
            for ref in mat[key].get("checked_production_locators",[]):
                refs.add((ref["source_id"],ref["locator"]))
        else:
            for link in r.get("model_row_candidates",[]):
                if link.get("draft_scope")!="consolidated":continue
                status,body=rows.get(link.get("row_number"),("",""))
                if status:labels.add(status.strip())
                if body:raw.add(body)
        out[key]={"labels":sorted(labels),"checked_candidates":[{"source_id":sid,"locator":loc} for sid,loc in sorted(refs)],
                  "raw_rows":sorted(raw),"mapping":r.get("model_mapping_status","Unknown")}
    return out

def compare_anchors(prior,current):
    old=anchored_snapshot(prior);new=anchored_snapshot(current)
    baseline=isinstance(prior,dict) and "request_item_review" in prior
    changes=[]
    for key in sorted(old.keys()|new.keys()):
        a,b=old.get(key),new.get(key)
        if a is None:status="Newly indexed anchor" if baseline else "Prior baseline unavailable"
        elif b is None:status="Prior anchor not reidentified"
        elif not a["labels"] or not b["labels"]:
            status="Mapping changed; review required" if a!=b else "No comparable mapped draft labels"
        elif a==b:status="Same mapped observations; not reverified"
        else:status="Changed mapped observations; review required"
        changes.append({"source_id":key[0],"locator":key[1],"marker":key[2],"requested":key[3],
                        "comparison":status,"prior":a,"current":b})
    return {"scope":ANCHOR_SCOPE,"prior_inventory_available":baseline,
            "prior_anchor_count":len(old),"current_anchor_count":len(new),
            "counts":dict(Counter(r["comparison"] for r in changes)),"items":changes}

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
            "anchor_comparison":compare_anchors(prior,current),
            "scope":"Comparison of unverified model labels for uniquely matching exact request wording only. New, altered or ambiguous request wording may not match. A changed or unchanged label does not prove fulfillment, absence or closure. Compare both source records and coverage."}
