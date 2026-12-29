"""Filterable detailed supporting inventory, independent of the short report.
All content is untrusted data; cells are literal strings, never formulas.
The JSON ledger remains authoritative for full nested structures and original drafts.
"""
import io,json
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from report_focus import model_tables,table_kind

def evidence_workbook(ledger):
    book=Workbook(write_only=True);names={d["id"]:d["path"] for d in ledger.get("manifest",{}).get("documents",[])}
    def val(v):
        if v is None:return ""
        if isinstance(v,(dict,list,tuple)):v=json.dumps(v,ensure_ascii=False)
        return ILLEGAL_CHARACTERS_RE.sub("",str(v))
    def add_sheet(title,headers,rows,widths=None):
        sheet=book.create_sheet(title);sheet.freeze_panes="A2"
        for j,h in enumerate(headers,1):sheet.column_dimensions[get_column_letter(j)].width=(widths or [])[j-1] if widths and j<=len(widths) else 30
        def row(values,head=False):
            cells=[]
            for v in values:
                value=val(v)
                if len(value)>32700:value=value[:32620]+" [Cell excerpt: complete value retained in JSON ledger]"
                c=WriteOnlyCell(sheet,value=value);c.data_type="s"
                c.alignment=Alignment(vertical="top",wrap_text=True)
                if head:c.font=Font(color="FFFFFF",bold=True);c.fill=PatternFill("solid",fgColor="20334C")
                cells.append(c)
            sheet.append(cells)
        row(headers,True);count=1
        for record in rows:
            if count>=1048576:raise ValueError("Evidence workbook exceeds spreadsheet row limit; download JSON ledger")
            row(record);count+=1
        if count>1:sheet.auto_filter.ref=f"A1:{get_column_letter(len(headers))}{count}"
    add_sheet("Read me",["Section","Purpose"],[
        ["Scope","Local extraction and deterministic leads only; no model analysis or request reconciliation." if ledger.get("local_only_review") else "Source inventory, curated summaries and reconciliation of fictional records, with locator checks. No live model response." if ledger.get("illustrative_preview") else "Source inventory, model-generated summaries, request reconciliation, leads and verification checks. Neither locator checks nor model statuses establish factual or legal correctness."],
        ["Original documents","Open the named original source files and cited pages/lines. No original document is recreated by this workbook."],
        ["Focused report","The local preview is bounded; this workbook retains the available local source inventory and candidate leads. No model-generated findings exist." if ledger.get("local_only_review") else "Curated demonstration: all original source identifiers and curated investigation rows remain available." if ledger.get("illustrative_preview") else "The principal narrative may select material records and omit displayed detail. All available model drafts and original source IDs remain here or in the complete JSON evidence ledger."],
        ["Fictional example" if ledger.get("illustrative_preview") else "Review status","Illustrative curated fictional data; no live model response." if ledger.get("illustrative_preview") else str(ledger.get("global_status","Not assessed"))],
        ["Citations","Locator existence only; verify all claims independently."],
        ["Request reconciliation","Use the qualified review-status column and scope. Original response rows are preserved for audit only; raw assertions are not verified production or completeness findings."],
        ["Large cells","Excel limits each cell; exceptionally long nested values are identified as excerpts. Full data is always in the JSON ledger."],
    ],[26,105])
    coverage={d.get("source_id"):d for d in (ledger.get("report_coverage") or {}).get("documents",[]) if d.get("source_id")}
    from investigative_layout import request_rows,SCOPE
    items=request_rows(ledger)
    if items:
        add_sheet("Production status review",["Request file","Source ID","Original locator","Item marker","Exact wording","Verified coverage (local review)","Custodian assertion (separate)","User-reported custodian(s)","Original draft labels (unverified)","Review flags","Checked candidate locators","Lexical candidates","Qualification"],
            ([r["file"],r["source_id"],r["locator"],r["marker"],r["wording"],r["verified_coverage"],r["custodian_assertion"],r["custodian_notes"],r["draft_labels"],r["review_flags"],r["candidate_refs"],r["lexical_refs"],SCOPE] for r in items),[50,35,28,15,100,40,60,40,75,75,80,80,100])
    delivery=ledger.get("delivery_register") or {}
    if delivery.get("rows"):
        add_sheet("Reported delivery register",["Version","Kind","Custodian (user supplied)","Request reference","Reported date","Time zone / qualification","Basis (unverified)","Filename","SHA-256","Qualification"],
            ([r["version"],r["kind"],r["custodian"],r["request_ref"],r["date"],r["timezone"],r["basis"],f["path"],f["sha256"],r["qualification"]] for r in delivery["rows"] for f in r["files"]),[12,35,35,40,18,25,90,50,66,60])
        add_sheet("Reported receipt leads",["Custodian","Request reference","Reported date","Time zone / qualification","Basis","Versions","Files","Scope"],
            ([r["custodian"],r["request_ref"],r["date"],r["timezone"],r["basis"],r["versions"],r["files"],delivery["scope"]] for r in delivery["receipt_leads"]),[35,40,18,30,90,22,90,110])
    if ledger.get("portable_history_warning"):
        add_sheet("Continuation limitation",["Qualification"],[[ledger["portable_history_warning"]]],[110])
    history=ledger.get("portable_continuation") or {}
    if history:
        add_sheet("Continuation sources",["Prior version","Filename","Prior source ID","Comparison","Prior category","Current category","Digest-matching current filenames","Qualification"],
            ([history["prior_version"],r["path"],r["source_id"],r["status"],r["prior_category"],r["current_category"],r["same_digest_paths"],history["scope"]] for r in history["files"]),[15,55,35,55,22,22,80,100])
        add_sheet("Continuation observations",["Prior version","Source ID","Locator","Marker","Excerpt digest","Comparison","Prior labels (historical)","Current labels","Prior candidate locators (not current citations)","Current candidate locators","Qualification"],
            ([history["prior_version"],r["source_id"],r["locator"],r["marker"],r["excerpt_sha256"],r["status"],r["prior_labels"],r["current_labels"],r["prior_candidate_refs"],r["current_candidate_refs"],history["scope"]] for r in history["anchors"]),[15,35,30,18,66,55,60,60,80,80,100])
        if history.get("older_versions"):
            add_sheet("Older continuation sources",["Prior version","Filename","Source ID","Comparison","Prior category","Current category","Qualification"],
                ([v["prior_version"],r["path"],r["source_id"],r["status"],r["prior_category"],r["current_category"],v["scope"]] for v in history["older_versions"] for r in v["files"]),[15,55,35,55,22,22,100])
            add_sheet("Older continuation anchors",["Prior version","Source ID","Locator","Marker","Comparison","Prior labels","Current labels","Prior candidate locators (historical)","Qualification"],
                ([v["prior_version"],r["source_id"],r["locator"],r["marker"],r["status"],r["prior_labels"],r["current_labels"],r["prior_candidate_refs"],v["scope"]] for v in history["older_versions"] for r in v["anchors"]),[15,35,30,18,55,60,60,80,100])
    if (ledger.get("matter_context") or {}).get("fields"):
        from matter_context import display_rows
        add_sheet("Matter details",["Field","User supplied (not verified evidence)"],display_rows(ledger["matter_context"]["fields"]),[35,100])
    add_sheet("Source register",["Source ID","Filename","Role","Extraction","Local extraction coverage" if ledger.get("local_only_review") else "Batch coverage","Excluded locators","Review flags","Final-selection omissions"],
        [[d.get("id"),d.get("path"),d.get("role"),d.get("status"),coverage.get(d.get("id"),{}).get("status"),coverage.get(d.get("id"),{}).get("excluded_or_unprocessed_locators"),coverage.get(d.get("id"),{}).get("review_flags"),coverage.get(d.get("id"),{}).get("not_in_final_selected_original_evidence")] for d in ledger.get("manifest",{}).get("documents",[])],[30,40,20,20,40,45,65,45])
    drafts=[]
    if ledger.get("global_report_candidate"):drafts.append(("Local evidence review (no AI)" if ledger.get("local_only_review") else "Consolidated draft",ledger["global_report_candidate"]))
    if (ledger.get("limited_cross_group_draft") or {}).get("report"):drafts.append(("Limited cross-group draft",ledger["limited_cross_group_draft"]["report"]))
    for n,b in enumerate(ledger.get("batches",[]),1):
        if b.get("report"):drafts.append((f"Batch {n} (local only)",b["report"]))
    for g in (ledger.get("group_execution") or {}).get("groups",[]):
        if (g.get("result") or {}).get("report"):drafts.append((f"Group {g.get('group')} (local only)",g["result"]["report"]))
    if not drafts and ledger.get("fallback_report"):drafts.append(("Batch-local draft",ledger["fallback_report"]))
    # Preserve original headers/rows rather than flattening different AI table layouts into the wrong columns.
    def rows_kind(kind):
        for label,draft in drafts:
            for _,_,header,rows in model_tables(draft):
                if table_kind(header)==kind:
                    for _,cells in rows:
                        sid=cells[0].strip("*` ")
                        yield [label,names.get(sid,sid),sid," | ".join(f"{h}: {v}" for h,v in zip(header,cells))]
    add_sheet("Substantive summaries",["Draft scope","Record","Identifier","Original model inventory row"],rows_kind("source_inventory"),[25,40,30,110])
    def reconciliation_rows():
        from report_consistency import review_statuses
        from ai_report_export import calibrated_draft,qualify_limited_display
        for label,draft in drafts:
            partial=(label!="Consolidated draft" or bool(ledger.get("batch_only_review")) or ledger.get("strict_extraction_coverage_gate") is False or bool((ledger.get("limited_cross_group_draft") or {}).get("report")))
            scope=("Reviewed evidence only; overall request status unknown." if partial else "Supplied evidence only; independent verification required, not a fulfillment certification.")
            audits={a["row"]:a["display_status"] for a in review_statuses(draft)}
            for _,_,header,rows in model_tables(draft):
                if table_kind(header)!="reconciliation":continue
                status_index=next((i for i,h in enumerate(header) if "status" in h.casefold()),None)
                for raw,cells in rows:
                    sid=cells[0].strip("*` ")
                    raw_status=cells[status_index] if status_index is not None else ""
                    display=audits.get(raw,raw_status)
                    display=calibrated_draft(display)
                    if str(display).strip("* ").casefold()=="fully produced":display="Record identified; completeness unverified"
                    if partial:
                        # On status cells recognize exact status labels regardless of
                        # model capitalization. Do not alter the original row.
                        known=str(display).strip("* ").upper()
                        if known in ("NO RESPONSIVE DOCUMENT IDENTIFIED","NOT PRODUCED","PARTIALLY PRODUCED"):display=known
                        display=qualify_limited_display(display)
                    display=display.strip("* ") or "No status identified; review required"
                    yield [label,names.get(sid,sid),sid,display,scope,raw_status," | ".join(f"{h}: {v}" for h,v in zip(header,cells))]
    add_sheet("Request reconciliation",["Draft scope","Request","Request ID","Qualified review status","Scope / qualification","Original status (audit only)","Original reconciliation row (audit only)"],reconciliation_rows(),[25,22,20,48,65,32,145])
    from batch_review_report import applicable,build
    gaps=(ledger.get("batch_review_package") or build(ledger))["gap_review"] if applicable(ledger) else (ledger.get("production_gap_review") or {})
    add_sheet("Production gaps",["Category","Request item","Requested records","Original model status (audit only)","Documented gap","Review / follow-up","Citations","Qualification"],
        ([group["title"],item["item"],item["requested"],item["model_status"],item["gap"],item["question"],item["citations"],item["qualification"]] for group in gaps.get("groups",[]) for item in group["items"]),[39,15,50,24,65,65,55,45])
    if applicable(ledger):
        review_pack=build(ledger,include_gap_inventory=True)
        candidates=review_pack["gap_inventory"]
        add_sheet("Original request reconciliation",["Original request file","Exact request locator","Original item marker","Original request wording","Qualified review outcome","Linked batch model statuses (local only)","Checked batch production locators","Separate lexical retrieval leads","Mapping qualification"],
            ([names.get(r["source_id"],r["source_id"]),r["locator"],r["marker"],r["text"],r["review_outcome"],
              "; ".join(row["draft_scope"]+": "+row["qualified_label"] for row in r["linked_rows"]),
              "; ".join((names.get(x["source_id"]) or x["source_id"])+" · "+x["locator"] for x in r["checked_production_locators"]),
              "; ".join((names.get(x["source_id"]) or x["source_id"])+" · "+x["locator"] for x in r.get("candidate_locations",[])),
              "Original item anchored only if exact request locator and marker/wording mapped. No overall absence, completeness or responsiveness certification."] for r in review_pack["request_matrix"]),[40,24,20,100,65,65,90,90,70])
        add_sheet("Batch follow-up inventory",["Batch","Batch item label","Category (batch-local)","Requested wording","Batch model status (audit only)","Possible gap","Review question","Checked production locators","Qualification"],
            ([r["batch"],r["item"],r["category"],r["requested"],r["model_status"],r["gap"],r["question"],
              "; ".join((names.get(x["source_id"]) or x["source_id"])+" · "+x["locator"] for x in r["verified_production_locators"]),
              "Source-located batch model statement; no independent responsiveness, global absence or completeness finding."] for r in candidates),[12,20,52,75,35,85,85,65,80])
    timeline=ledger.get("event_timelines") or {}
    for title,key in [("Underlying events","underlying_events"),("Records request timeline","records_investigation"),("Other dates","dates_for_review")]:
        add_sheet(title,["Date","Original date text","Event candidate","Source file","Source ID","Locator","Source context","Status"],
            ([r.get("date"),r.get("date_text"),r.get("event"),names.get(r.get("source_id")),r.get("source_id"),r.get("locator"),r.get("context"),r.get("status")] for r in timeline.get(key,[])),[18,21,42,36,30,18,85,48])
    request_review=ledger.get("request_item_review") or {}
    batch_compare=ledger.get("batch_comparison_review") or {}
    add_sheet("Cross-batch comparison",["Request item","Requested wording","Review outcome","Batch rows present","Model candidate batches","Qualification"],
        ([g["item"],g["requested"],g["outcome"],g["row_batches"],g["candidate_batches"],batch_compare.get("scope")] for g in batch_compare.get("groups",[])),[25,85,65,22,25,80])
    add_sheet("Cross-batch candidate rows",["Request item","Requested wording","Batch","Original model label","Production locators checked","Original responsive wording","Original citations","Locator check status"],
        ([g["item"],g["requested"],r["batch"],r["model_status"],"; ".join((names.get(c["source_id"]) or c["source_id"])+" · "+c["locator"] for c in r["production_locators"]),r["responsive_text"],r["citations"],r["citation_review"]] for g in batch_compare.get("groups",[]) for r in g["rows"]),[24,75,12,28,90,90,90,25])
    add_sheet("Numbered request candidates",["Request source","Source ID","Locator","Item marker","Marker origin","Section hint","Item role hint","Extracted item wording","Lexical candidate units","Top candidate sources and locators","Model row mapping","Mapped draft rows","Mapping review reasons","Review qualification"],
        ([names.get(r["source_id"]),r["source_id"],r["locator"],r["marker"],r.get("marker_origin","explicit text"),r.get("section_hint"),r.get("item_role_hint"),r["text"],r.get("lexical_candidate_count",0),"; ".join((names.get(ref["source_id"]) or ref["source_id"])+" · "+ref["locator"] for ref in r.get("candidate_locations",[])),r.get("model_mapping_status"),r.get("model_row_candidates"),r.get("mapping_review_reasons",[]),request_review.get("scope")] for r in request_review.get("items",[])),[38,30,20,15,36,40,55,95,20,95,48,55,65,70])
    add_sheet("Visual-page review",["Candidate","Source file","Source ID","Page","Region locator","Observation","Bounding rectangle","Qualification"],
        ([r["kind"],names.get(r["source_id"]),r["source_id"],r["locator"],r["layout_locator"],r["observation"],r["bbox"],r["qualification"]] for r in (ledger.get("pdf_layout_review") or {}).get("observations",[])),[35,40,30,18,23,75,30,80])
    discovery=ledger.get("discovery_inventory") or {}
    for title,key,field in [("People and roles","people_candidates","name_candidate"),("Discovery leads","signals","kind")]:
        add_sheet(title,["Candidate","Source file","Source ID","Locator","Source excerpt","Qualification"],
            ([r.get(field),names.get(r.get("source_id")),r.get("source_id"),r.get("locator"),r.get("quote"),r.get("qualification")] for r in discovery.get(key,[])),[32,36,30,20,85,65])
    add_sheet("Relationship candidates",["Identifier","Source file","Source ID","Locator","Scope"],
        ([g["identifier"],names.get(node["source_id"]),node["source_id"],loc,"Shared identifier mention; not proof of causal connection"] for g in (ledger.get("evidence_relationships") or {}).get("groups",[]) for node in g["records"] for loc in node["locators"]),[23,40,30,20,65])
    add_sheet("Coverage exceptions",["File","Source ID","Status","Reason","Excluded or unprocessed locators","Review flags","Batch issues","Not selected in final evidence"],
        ([d.get("file"),d.get("source_id"),d.get("status"),d.get("reason_if_not_considered"),d.get("excluded_or_unprocessed_locators"),d.get("review_flags"),d.get("batch_issues"),d.get("not_in_final_selected_original_evidence")] for d in (ledger.get("report_coverage") or {}).get("documents",[]) if d.get("excluded_or_unprocessed_locators") or d.get("review_flags") or d.get("reason_if_not_considered") or d.get("not_in_final_selected_original_evidence")),[40,30,42,60,45,65,55,55])
    def coverage_locator_rows():
        for d in (ledger.get("report_coverage") or {}).get("documents",[]):
            for loc in d.get("excluded_or_unprocessed_locators",[]):yield [d.get("file"),d.get("source_id"),loc,"Excluded or unprocessed",""]
            for flag in d.get("review_flags",[]):yield [d.get("file"),d.get("source_id"),flag.get("locator"),"Extraction review flag",flag.get("reason")]
            for issue in d.get("batch_issues",[]):yield [d.get("file"),d.get("source_id"),issue.get("locator"),"Batch issue",issue.get("reason")]
            for loc in d.get("not_in_final_selected_original_evidence",[]):yield [d.get("file"),d.get("source_id"),loc,"Not in final selected evidence",""]
    add_sheet("Coverage locators",["Source file","Source ID","Exact locator","Issue","Details"],coverage_locator_rows(),[40,30,22,40,65])
    def citation_rows():
        checks=[("Consolidated",ledger.get("citation_review")),("Limited synthesis",(ledger.get("limited_cross_group_draft") or {}).get("citation_review")),("Batch-local fallback",ledger.get("fallback_citation_review"))]
        checks += [(f"Batch {i}",b.get("citation_review")) for i,b in enumerate(ledger.get("batches",[]),1)]
        for label,review in checks:
            if review:
                for ref in review.get("references",[]):yield [label,names.get(ref.get("source_id"),ref.get("source_id")),ref.get("source_id"),ref.get("locator"),ref.get("status"),ref.get("missing_locators")]
    add_sheet("Citation checks",["Draft scope","Source file","Source ID","Locator","Locator check only","Missing locators"],citation_rows(),[27,40,30,22,30,45])
    financial=ledger.get("financial_review") or {}
    add_sheet("Financial review leads",["Lead","Invoice ID","Register","Sheet","Review summary","Positive entries","Negative entries","Net recognized entries","Labeled invoice","Difference","Reversal links","Qualification"],
        ([f["kind"],f["invoice_id"],names.get(f["source_id"],f["source_id"]),f["sheet"],f["summary"],f["amounts"].get("positive_entries"),f["amounts"].get("negative_entries"),f["amounts"].get("signed_register_total"),f["amounts"].get("labeled_invoice_amount"),f["amounts"].get("delta_register_total_minus_invoice"),f.get("matched_reversals"),financial.get("scope")] for f in financial.get("findings",[])),[45,20,36,22,85,18,18,22,20,20,30,85])
    add_sheet("Financial source references",["Invoice ID","Source file","Source ID","Exact locator","Source excerpt"],([f["invoice_id"],names.get(r["source_id"],r["source_id"]),r["source_id"],r["locator"],r["quote"]] for f in financial.get("findings",[]) for r in f["references"]),[22,40,30,25,95])
    procurement=ledger.get("procurement_review") or {}
    add_sheet("Procurement chronology",["Lead","Order ID","Contract ID","Order date","Related approval date","Calendar days","Link basis","Earlier approval candidates","Other later approvals","Qualification"],
        ([f["kind"],f["order_id"],f["contract_id"],f["order_date"],f["approval_date"],f["calendar_days"],f["link_basis"],f["earlier_or_same_day_approvals"],f["other_later_approvals"],f["qualification"]] for f in procurement.get("findings",[])),[50,22,20,20,20,15,65,55,55,80])
    add_sheet("Procurement source refs",["Order ID","Source file","Source ID","Locator","Exact excerpt"],
        ([f["order_id"],names.get(r["source_id"],r["source_id"]),r["source_id"],r["locator"],r["quote"]] for f in procurement.get("findings",[]) for r in f["references"]),[25,45,30,25,95])
    repeated=ledger.get("repeated_evidence_review") or {}
    add_sheet("Repeated file leads",["Group","Byte-identical source file","Source ID","Qualification"],
        ([g["group_id"],names.get(sid),sid,repeated.get("scope")] for g in repeated.get("identical_file_groups",[]) for sid in g["source_ids"]),[25,45,30,85])
    add_sheet("Repeated text leads",["Group","Source file","Source ID","Locator","Exact extracted excerpt","Qualification"],
        ([g["group_id"],names.get(r["source_id"]),r["source_id"],r["locator"],r["quote"],repeated.get("scope")] for g in repeated.get("repeated_text_groups",[]) for r in g["records"]),[25,45,30,24,95,85])
    add_sheet("Contract term leads",["Contract identifier","Kind","Date","Status","Source clause","Qualification","Follow-up","Related candidates"],
        ([f.get("contract_identifier"),f.get("kind"),f.get("date"),f.get("status"),f.get("clause"),f.get("qualification"),f.get("followup"),f.get("renewal_candidates")] for f in (ledger.get("temporal_obligations_screen") or {}).get("findings",[])),[25,25,15,40,70,55,65,70])
    statutory=ledger.get("louisiana_statutory_screen") or {}
    add_sheet("Statutory review leads",["Authority","Issue","Status","Review question","Official statute URL","Source file","Source ID","Locator","Scope"],
        ([check.get("authority"),check.get("title"),check.get("status"),check.get("review_question"),check.get("url"),names.get(ref.get("source_id"),ref.get("source_id")),ref.get("source_id"),ref.get("locator"),statutory.get("scope")] for check in statutory.get("checks",[]) for ref in (check.get("candidate_locations") or [{}])),[20,35,35,85,55,45,30,20,75])
    revision=ledger.get("revision_review") or {}
    if revision:
        add_sheet("Revision changes",["Matching requested record","Prior item","New item","Prior draft label","Current draft label","Prior citations","Current citations"],
            ([r["requested"],r["old_item"],r["new_item"],r["old_status"],r["new_status"],r["old_citations"],r["new_citations"]] for r in revision.get("changes",[])),[65,20,20,35,35,65,65])
        anchored=revision.get("anchor_comparison") or {}
        if anchored:
            add_sheet("Revision anchor log",["Request source ID","Original locator","Original item","Requested excerpt","Comparison","Prior model labels","Current model labels","Prior checked candidate locators","Current checked candidate locators","Qualification"],
                ([r["source_id"],r["locator"],r["marker"],r["requested"],r["comparison"],(r.get("prior") or {}).get("labels"),(r.get("current") or {}).get("labels"),(r.get("prior") or {}).get("checked_candidates"),(r.get("current") or {}).get("checked_candidates"),anchored["scope"]] for r in anchored.get("items",[])),[35,25,18,85,55,55,55,65,65,90])
        add_sheet("New revision sources",["File added in revision","Scope"],([f,revision["scope"]] for f in revision.get("added_files",[])),[65,100])
    def raw_rows():
        for label,draft in drafts:
            for line_n,line in enumerate(draft.splitlines(),1):
                for offset in range(0,max(1,len(line)),30000):
                    yield [label,line_n,offset//30000+1,line[offset:offset+30000]]
    add_sheet("Original draft text",["Scope","Line","Part","Original text (unverified)"],raw_rows(),[30,12,12,115])
    out=io.BytesIO();book.save(out);return out.getvalue()
