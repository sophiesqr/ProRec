"""Authenticated, no-model evidence review across all usable local source units."""
from collections import Counter,defaultdict

def collect_screens(db_path,requests,production,manifest):
    """Shared deterministic review panels for local preview and AI report."""
    from evidence_relationships import relationships
    from pdf_layout_review import layout_review_from_db
    from discovery_inventory import discover
    from event_timelines import timelines
    from financial_review import screen_finance
    from procurement_review import screen as screen_procurement
    from repeated_evidence import screen as screen_repeated
    from temporal_obligations import screen_temporal_obligations
    from louisiana_compliance import screen
    return {
        "evidence_relationships":relationships(requests,production),
        "pdf_layout_review":layout_review_from_db(db_path,manifest["documents"]),
        "discovery_inventory":discover(production),
        "event_timelines":timelines(requests,production,manifest),
        "financial_review":screen_finance(production),
        "procurement_review":screen_procurement(production),
        "repeated_evidence_review":screen_repeated(db_path,production,manifest),
        "temporal_obligations_screen":screen_temporal_obligations(requests,production),
        "louisiana_statutory_screen":screen(requests,production),
    }

def local_coverage(manifest,requests,production):
    counts=Counter(e.source_id for e in requests+production)
    flags=defaultdict(list)
    for issue in manifest.get("extraction_issues",[]):flags[issue["id"]].append(issue)
    rows=[]
    for d in manifest["documents"]:
        sid=d["id"];issues=flags[sid];count=counts.get(sid,0)
        excluded=[x["locator"] for x in issues if not x.get("included_text")]
        review_flags=[{"locator":x["locator"],"reason":x["method"]+" / "+x["status"],"text_in_local_review":bool(x.get("included_text"))} for x in issues]
        state="NO USABLE LOCAL TEXT" if not count else "PARTIAL OR FLAGGED EXTRACTION" if issues or d["status"]!="complete" else "USABLE LOCAL TEXT INDEXED"
        rows.append({"file":d["path"],"source_id":sid,"status":state,"extraction_status":d["status"],"included_unit_count":count,
                     "reason_if_not_considered":"No usable extracted text assigned to local review." if not count else "",
                     "excluded_or_unprocessed_locators":excluded,"review_flags":review_flags,"not_in_final_selected_original_evidence":[]})
    for filename in manifest.get("unindexed_uploads",[]):
        reason=manifest.get("rejected_uploads",{}).get(filename)
        rows.append({"file":filename,"source_id":None,"status":"NO USABLE LOCAL TEXT","extraction_status":"not indexed",
                     "included_unit_count":0,"reason_if_not_considered":("Upload rejected: "+reason if reason else "File missing from index; verify upload."),
                     "excluded_or_unprocessed_locators":[],"review_flags":[],"not_in_final_selected_original_evidence":[]})
    return {"documents":rows,"not_considered_files":sum(r["included_unit_count"]==0 for r in rows),
            "partial_or_flagged_files":sum(r["status"]=="PARTIAL OR FLAGGED EXTRACTION" for r in rows),
            "scope_note":"Local extraction coverage only. No AI call or model assessment. Usable text is not a completeness certification."}

def build(db_path,request_ids,production_ids,*,uploaded_names=None,rejected_uploads=None):
    from evidence_batching import plan
    from request_item_review import numbered_request_review
    p=plan(db_path,request_ids,production_ids,uploaded_names=uploaded_names,rejected_uploads=rejected_uploads,local_only=True)
    req=p["requests"];prod=[e for b in p["batches"] for e in b]
    if p["manifest"]["unassigned_ids"]:raise ValueError("Assign every indexed file a role before local review")
    if not prod:raise ValueError("No usable production text for evidence leads")
    manifest=p["manifest"];names={d["id"]:d["path"] for d in manifest["documents"]}
    items=numbered_request_review(req,None,prod,names);items["local_only"]=True
    items["status"]="LOCAL REQUEST INVENTORY — NO AI RECONCILIATION"
    for item in items["items"]:item["model_mapping_status"]="Not assessed by AI in this local review"
    lines=["## Local evidence review — no AI",f"{len(req)} usable request units and {len(prod)} usable production units screened locally. No external model calls.",
           "These are candidate leads and extraction checks, not a substantive determination of responsiveness, missing records, improper conduct or legal compliance.",
           "## Numbered request candidates and possible source leads",
           "The candidate locators below use lexical and identifier matching only. A similar source may be a request copy, template or unrelated document; no match never proves absence.",
           "| Item candidate | Request wording (excerpt) | Request source | Possible production locators |",
           "|---|---|---|---|"]
    for item in items["items"][:30]:
        def esc(t):return str(t or "").replace("|","¦").replace("\n"," ")
        request_ref=f"[Source: {item['source_id']} | Locator: {item['locator']}]"
        candidates="; ".join(f"[Source: {r['source_id']} | Locator: {r['locator']}]" for r in item["candidate_locations"][:3])
        lines.append("| "+" | ".join([esc(item["marker"]+" · "+item["item_role_hint"]),esc(item["text"][:500]),request_ref,candidates or "No lexical candidate shown; verify sources"])+" |")
    if len(items["items"])>30:lines.append(f"{len(items['items'])-30} additional numbered candidates in the downloadable local evidence workbook.")
    if not items["items"]:lines.append("No explicit numbered candidates were recognized. The requested scope may still be present in the source documents.")
    review={"local_only_review":True,"global_status":"LOCAL EVIDENCE REVIEW — ZERO AI CALLS","global_report_candidate":"\n".join(lines),
            "manifest":manifest,"request_item_review":items,"report_coverage":local_coverage(manifest,req,prod),
            "local_screening_scope":"Deterministic review candidates from all usable extracted evidence; no model analysis or legal conclusion."}
    review.update(collect_screens(db_path,req,prod,manifest))
    return review

def preview_view(review):
    """Bound browser payload; downloadable workbook recomputes complete local review."""
    view=dict(review)
    view["manifest"]={"documents":[{k:d.get(k) for k in ("id","path","role","status")} for d in review["manifest"]["documents"]],"local_only":True}
    timeline=review["event_timelines"];view["event_timelines"]=dict(timeline,**{key:timeline.get(key,[])[:250] for key in ("underlying_events","records_investigation","dates_for_review")})
    discovery=review["discovery_inventory"];view["discovery_inventory"]=dict(discovery,signals=discovery.get("signals",[])[:200],people_candidates=discovery.get("people_candidates",[])[:200])
    rel=review["evidence_relationships"];view["evidence_relationships"]=dict(rel,groups=[dict(g,records=[dict(n,locators=n["locators"][:4]) for n in g["records"][:6]],requests=[]) for g in rel.get("groups",[])[:25]])
    for key,field,limit in [("pdf_layout_review","observations",100),("temporal_obligations_screen","findings",25),("financial_review","findings",25),("procurement_review","findings",25)]:
        a=review[key];view[key]=dict(a,**{field:[dict(x,references=x["references"][:12]) if "references" in x else x for x in a.get(field,[])[:limit]]})
    repeats=review["repeated_evidence_review"];view["repeated_evidence_review"]=dict(repeats,identical_file_groups=[dict(g,source_ids=g["source_ids"][:12]) for g in repeats.get("identical_file_groups",[])[:10]],repeated_text_groups=[dict(g,records=g["records"][:8]) for g in repeats.get("repeated_text_groups",[])[:10]])
    view["request_item_review"]=dict(review["request_item_review"],items=[])
    coverage=review["report_coverage"];view["report_coverage"]=dict(coverage,documents=[dict(row,review_flags=row["review_flags"][:30],excluded_or_unprocessed_locators=row["excluded_or_unprocessed_locators"][:30]) for row in coverage["documents"] if row["included_unit_count"]==0 or row["status"]=="PARTIAL OR FLAGGED EXTRACTION"][:100])
    # Only these panels are used by the guided local renderer, so avoid sending
    # the full keyword statutory index back to the browser (it remains local).
    view.pop("louisiana_statutory_screen",None)
    return view
