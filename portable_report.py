"""Build a self-contained offline HTML verification report from authorized local sources.

No external links, credentials or live session URLs. Source page pictures are bounded
and stored in the downloaded file, not sent to a new service. This is a supplementary
verification artifact; the original PDF and full evidence ledger remain authoritative.
"""
import json,html
from collections import OrderedDict
from guided_ui import PAGE
from source_ui import SOURCE_UI_JS
from source_verification import reference_candidates
from source_view import inspect_source
from report_focus import focus_draft,is_large
from ai_report_export import calibrated_draft
from report_consistency import qualify_statuses

MAX_PDF_PAGES=35
MAX_SOURCE_UNITS=160
MAX_CAPTURE_BYTES=24*1024*1024 # encoded snapshot JSON, not the uploaded originals
MAX_NARRATIVE=100000

def safe_json(value):
    return json.dumps(value,ensure_ascii=True,separators=(",",":")).replace("<","\\u003c").replace("&","\\u0026")

def display_ledger(ledger):
    # Never embed unrelated raw batch drafts or private session IDs. Use the focused
    # report already intended for human reading, with supporting visible panels.
    fields=("manifest","global_status","status_consistency_review","production_gap_review","event_timelines",
            "evidence_relationships","discovery_inventory","temporal_obligations_screen","report_coverage","revision_review","financial_review","procurement_review","repeated_evidence_review",
            "focused_report_review","strict_extraction_coverage_gate","illustrative_preview","local_screening_scope","pdf_layout_review","request_item_review")
    view={k:ledger[k] for k in fields if k in ledger}
    from batch_review_report import applicable,build
    batch_pack=(ledger.get("batch_review_package") or build(ledger)) if applicable(ledger) else None
    if batch_pack:
        view["production_gap_review"]=batch_pack["gap_review"]
        view["focused_report_review"]={"scope":batch_pack["scope"],"batch_review":True}
    raw=ledger.get("focused_display_draft") or ledger.get("qualified_display_draft") or ledger.get("batch_comparison_display") or ledger.get("global_report_candidate") or (ledger.get("limited_cross_group_draft") or {}).get("report") or ledger.get("fallback_report") or ""
    raw=batch_pack["draft"] if batch_pack else qualify_statuses(calibrated_draft(raw),ledger.get("status_consistency_review") or [])
    if not batch_pack and (ledger.get("batch_only_review") or (ledger.get("limited_cross_group_draft") or {}).get("report") or ledger.get("strict_extraction_coverage_gate") is False):
        from ai_report_export import qualify_limited_display
        raw=qualify_limited_display(raw)
    if not batch_pack and (is_large(ledger,raw) or len(raw)>MAX_NARRATIVE):
        focus=focus_draft(raw,ledger.get("manifest",{}).get("documents",[]))
        raw=focus["draft"];view["focused_report_review"]={k:v for k,v in focus.items() if k!="draft"}
    # New investigative reports use the same seven-section narrative in the
    # browser and downloaded HTML when it fits the explicit portable budget.
    structured=ledger.get("structured_display_draft")
    if isinstance(structured,str) and len(structured)<=MAX_NARRATIVE:
        raw=structured
    elif not ledger.get("illustrative_preview"):
        from investigative_layout import organize
        raw=organize("PROREC | PUBLIC RECORDS INVESTIGATION\n"+raw,ledger)
    view["focused_display_draft"]=raw
    if ledger.get("matter_context"):view["matter_context"]=ledger["matter_context"]
    if ledger.get("delivery_register"):
        d=ledger["delivery_register"];view["delivery_register"]={k:d[k] for k in ("scope","receipt_lead_count")};view["delivery_register"]["rows"]=d.get("rows",[])[:60]
    if ledger.get("portable_continuation"):
        c=ledger["portable_continuation"];view["portable_continuation"]={k:c[k] for k in ("prior_version","prior_saved_at","prior_cutoff","scope")};view["portable_continuation"]["files"]=c.get("files",[])[:80];view["portable_continuation"]["anchors"]=c.get("anchors",[])[:40];view["portable_continuation"]["older_versions"]=[{} for _ in c.get("older_versions",[])]
    if ledger.get("portable_history_warning"):view["portable_history_warning"]=ledger["portable_history_warning"]
    # Match the display caps, so unshown details stay in the workbook/JSON ledger.
    if view.get("focused_report_review"):
        if "event_timelines" in view:
            t=view["event_timelines"];view["event_timelines"]=dict(t,**{k:t.get(k,[])[:20] for k in ("underlying_events","records_investigation","dates_for_review")})
        if "discovery_inventory" in view:
            d=view["discovery_inventory"];view["discovery_inventory"]=dict(d,people_candidates=d.get("people_candidates",[])[:20],signals=d.get("signals",[])[:20])
        if "production_gap_review" in view:
            g=view["production_gap_review"];view["production_gap_review"]=dict(g,groups=[dict(group,items=group["items"][:12]) for group in g.get("groups",[])])
        if "evidence_relationships" in view:
            r=view["evidence_relationships"];view["evidence_relationships"]=dict(r,groups=r.get("groups",[])[:10])
        if "temporal_obligations_screen" in view:
            r=view["temporal_obligations_screen"];view["temporal_obligations_screen"]=dict(r,findings=r.get("findings",[])[:10])
    # A public/portable display never needs private job IDs, excluded-path metadata,
    # or the entire source-coverage unit list. Preserve scope/counts separately.
    if "discovery_inventory" in view:
        d=view["discovery_inventory"];view["discovery_inventory"]=dict(d,people_candidates=d.get("people_candidates",[])[:200],signals=d.get("signals",[])[:200])
    if "event_timelines" in view:
        t=view["event_timelines"];view["event_timelines"]=dict(t,**{k:t.get(k,[])[:250] for k in ("underlying_events","records_investigation","dates_for_review")})
    if "evidence_relationships" in view:
        r=view["evidence_relationships"];view["evidence_relationships"]=dict(r,groups=[dict(g,records=[dict(n,locators=n["locators"][:4]) for n in g["records"][:6]],requests=[]) for g in r.get("groups",[])[:25]])
    if "temporal_obligations_screen" in view:
        r=view["temporal_obligations_screen"];view["temporal_obligations_screen"]=dict(r,findings=[dict(x,renewal_candidates=[],automatic_renewal_language=[]) for x in r.get("findings",[])[:100]])
    if "repeated_evidence_review" in view:
        r=view["repeated_evidence_review"];view["repeated_evidence_review"]={"scope":r.get("scope",""),"file_group_count":r.get("file_group_count",0),"text_group_count":r.get("text_group_count",0),"identical_file_groups":[dict(x,source_ids=x["source_ids"][:12]) for x in r.get("identical_file_groups",[])[:10]],"repeated_text_groups":[dict(x,records=x.get("records",[])[:8]) for x in r.get("repeated_text_groups",[])[:10]]}
    if "procurement_review" in view:
        r=view["procurement_review"];view["procurement_review"]={"scope":r.get("scope",""),"findings":[dict(x,references=x.get("references",[])[:12]) for x in r.get("findings",[])[:25]]}
    if "financial_review" in view:
        r=view["financial_review"];view["financial_review"]={"scope":r.get("scope",""),"findings":[dict(x,references=x.get("references",[])[:12]) for x in r.get("findings",[])[:25]]}
    if "pdf_layout_review" in view:
        d=view["pdf_layout_review"];view["pdf_layout_review"]=dict(d,observations=d.get("observations",[])[:100])
    if "revision_review" in view:
        r=view["revision_review"];view["revision_review"]=dict(r,parent_id="prior-revision",changes=r.get("changes",[])[:30])
    if "request_item_review" in view:
        from request_item_review import display_items
        r=view["request_item_review"];view["request_item_review"]=dict(r,items=display_items(r))
    manifest=view.get("manifest",{})
    view["manifest"]={"documents":[{k:d.get(k) for k in ("id","path","role","status")} for d in manifest.get("documents",[])]}
    cov=view.get("report_coverage") or {}
    view["report_coverage"]={k:cov[k] for k in ("not_considered_files","partial_or_flagged_files","scope_note") if k in cov}
    return view

def references(view):
    names={d["id"]:d["path"] for d in view.get("manifest",{}).get("documents",[])}
    found=OrderedDict()
    def add(sid,loc,quote=""):
        if sid in names and isinstance(loc,str) and loc:
            key=(sid,loc)
            if key not in found:found[key]=""
            if not found[key] and isinstance(quote,str) and 3<=len(quote)<=500:found[key]=quote
    for ref in reference_candidates(view.get("focused_display_draft",""),names):
        for loc in ref["locators"]:add(ref["source_id"],loc,ref.get("adjacent_quote",""))
    # Direct request-item anchors before optional candidate production snippets.
    items=(view.get("request_item_review") or {}).get("items",[])
    for item in items:add(item["source_id"],item["locator"],str(item.get("text",""))[:500])
    for group in (view.get("production_gap_review") or {}).get("groups",[]):
        for item in group["items"]:
            for ref in reference_candidates(item.get("citations",""),names):
                for loc in ref["locators"]:add(ref["source_id"],loc)
    for group in (view.get("repeated_evidence_review") or {}).get("repeated_text_groups",[]):
        for ref in group.get("records",[]):add(ref["source_id"],ref["locator"],ref.get("quote","")[:500])
    for finding in (view.get("procurement_review") or {}).get("findings",[]):
        for ref in finding.get("references",[]):add(ref["source_id"],ref["locator"],str(ref.get("quote",""))[:500])
    for finding in (view.get("financial_review") or {}).get("findings",[]):
        for ref in finding.get("references",[]):add(ref["source_id"],ref["locator"],str(ref.get("quote",""))[:500])
    for key in ("underlying_events","records_investigation","dates_for_review"):
        for row in (view.get("event_timelines") or {}).get(key,[]):add(row["source_id"],row["locator"],row.get("context",""))
    for group in (view.get("evidence_relationships") or {}).get("groups",[])[:25]:
        for record in group["records"][:6]:
            for loc in record["locators"][:4]:add(record["source_id"],loc)
    for row in (view.get("pdf_layout_review") or {}).get("observations",[])[:100]:add(row["source_id"],row["layout_locator"])
    for item in items:
        for ref in item.get("candidate_locations",[]):add(ref["source_id"],ref["locator"])
    for key in ("signals","people_candidates"):
        for row in (view.get("discovery_inventory") or {}).get(key,[])[:200]:add(row["source_id"],row["locator"],row.get("quote",""))
    for finding in (view.get("temporal_obligations_screen") or {}).get("findings",[]):
        clause=finding["clause"];add(clause["source_id"],clause["locator"],clause.get("quote",""))
    return found

def create_html(ledger,db_path,records_dir,*,max_pdf_pages=MAX_PDF_PAGES,max_units=MAX_SOURCE_UNITS,max_capture_bytes=MAX_CAPTURE_BYTES):
    view=display_ledger(ledger);wanted=references(view);snapshots={};pages=0;total=0
    for (sid,loc),quote in wanted.items():
        if len(snapshots)>=max_units:break
        if loc.startswith("page:") and pages>=max_pdf_pages:continue
        try:
            base=inspect_source(db_path,records_dir,sid,loc,allow_ocr=False)
        except (ValueError,OSError,RuntimeError):
            continue
        data={"base":base}
        if quote and base["kind"]=="pdf_page":
            try:
                marked=inspect_source(db_path,records_dir,sid,loc,quote,allow_ocr=False)
                if marked.get("highlight_count"):data["marked"]=marked
            except (ValueError,OSError,RuntimeError):pass
        size=len(safe_json(data))
        if total+size>max_capture_bytes:continue
        snapshots[sid+"\u001f"+loc]=data;total+=size;pages+=base["kind"]=="pdf_page"
    view["portable_coverage"]={"requested":len(wanted),"captured":len(snapshots),"pdf_pages":pages}
    title="ProRec | Portable verification report"
    css=PAGE.split("<style>",1)[1].split("</style>",1)[0]
    renderer="function element(tag,text)"+PAGE.split("function element(tag,text)",1)[1].split("function openDemo()",1)[0]
    offline_js=r'''
const view=__VIEW_JSON__, snapshots=__SNAPSHOT_JSON__;
async function offlineSource(id,locator,quote){
 const snapshot=snapshots[id+"\u001f"+locator];if(!snapshot)throw Error("This cited source was not captured in the bounded offline report. Open the original record at the specified locator; refer to the full evidence workbook and ledger.");
 const result={...snapshot.base};
 if(result.kind==="extracted_unit"){
  const norm=s=>String(s||"").normalize("NFC").split(/\s+/).filter(Boolean).join(" ");
  result.quote_matches_extracted_text=Boolean(quote)&&norm(result.text).includes(norm(quote));result.highlight_status=result.quote_matches_extracted_text?"Exact extracted text match.":quote?"Exact wording not found in captured excerpt.":"Captured original extracted unit; verify the original file.";return result;
 }
 if(snapshot.marked&&quote===snapshot.marked.quote)return snapshot.marked;
 result.highlight_status=quote?"No pre-captured highlight for this wording. This offline page is the original visual capture; arbitrary exact-text PDF search requires the live source inspector.":"Captured original PDF page. Use the original PDF or live source inspector for further search.";
 return result;
}
renderLedger(view,"portable-",offlineSource);
'''
    js=SOURCE_UI_JS+"\n"+renderer+"\n"+offline_js.replace("__VIEW_JSON__",safe_json(view)).replace("__SNAPSHOT_JSON__",safe_json(snapshots))
    summary=f"Captured {len(snapshots)} of {len(wanted)} cited source units, including {pages} PDF pages. This file contains source images or excerpts, so store it securely. Uncaptured citations still show source identifiers and locators; use the original files, complete workbook, and JSON ledger. Exact PDF overlays are included only where a stated quotation was matched at export."
    body=f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"><title>{title}</title><style>{css}</style></head><body><header><strong>ProRec | Offline</strong></header><main><p class="eyebrow">Portable source verification · independent review required</p><h1>Public records investigation</h1><p class="notice">{html.escape(summary)}</p><p>{html.escape(str(view.get("global_status") or "Review required"))}</p><article id="portable-report" class="card"></article><section id="portable-gaps" class="card"></section><section id="portable-details" class="card"></section><p class="muted">This report runs entirely locally in your browser. It does not connect to ProRec or an AI service.</p></main><script>{js}</script></body></html>"""
    return body.encode("utf-8")
