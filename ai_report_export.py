"""Bounded draft exports. The JSON ledger remains the complete supporting artifact."""
import io, re

MAX_CHARS=500000

def calibrated_draft(draft):
    """Do not turn record identification into a certification of completeness.
    The original model wording remains unchanged in the JSON ledger.
    """
    import re
    value=re.sub(r"\*\*fully produced([.!])?\*\*",r"**Record identified; completeness unverified\1**",draft,flags=re.I)
    value=re.sub(r"(?i)\bFully produced based on (?:the )?supplied record identification\.",
                 "Record identified in the supplied production; completeness unverified.",value)
    return value

def report_text(ledger):
    lines=["PROREC | PUBLIC RECORDS INVESTIGATION",
           "AI-assisted draft • Independent source and legal verification required.",
           "Illustrative example — fictional records and curated analysis. No model call." if ledger.get("illustrative_preview") else str(ledger.get("global_status","NOT ASSESSED")),
           "Scope: supplied records only. Not a finding of statutory compliance or violation.",
           "Download the JSON evidence ledger for batch findings, complete diagnostics and supporting data.",""]
    draft=ledger.get("global_report_candidate")
    limited=ledger.get("limited_cross_group_draft") or {}
    review=ledger.get("citation_review")
    if (not isinstance(draft,str) or not draft.strip()) and isinstance(limited.get("report"),str) and limited["report"].strip():
        draft=limited.get("report")
        review=limited.get("citation_review")
        cov=limited.get("coverage",{})
        lines.extend(["LIMITED CROSS-GROUP DRAFT — NOT GLOBAL FINDINGS",
                      f"Selected {cov.get('selected_units','unknown')} of {cov.get('total_units','unknown')} production evidence units.",
                      "Omitted evidence may be responsive. Do not rely on global absence or fulfillment conclusions.",""])
    if not isinstance(draft,str) or not draft.strip():
        draft=ledger.get("fallback_report")
        review=ledger.get("fallback_citation_review")
        lines.extend(["BATCH-LOCAL DRAFTS ONLY — NOT GLOBAL FINDINGS","",])
    if not isinstance(draft,str) or not draft.strip():
        raise ValueError("No investigative draft available; download the evidence ledger instead")
    display=calibrated_draft(draft)
    consistency=ledger.get("status_consistency_review") or []
    if consistency:
        from report_consistency import qualify_statuses
        display=qualify_statuses(display,[f for f in consistency])
    if display!=draft:lines.append("Production status wording is qualified to avoid treating a matching record as verified completeness; original model wording is retained in the JSON ledger.")
    from production_gaps import production_gaps,checklist_text
    checklist=[]
    if ledger.get("global_report_candidate") or limited.get("report"):
        gap_review=ledger.get("production_gap_review") or production_gaps(draft,limited=not bool(ledger.get("global_report_candidate")) or ledger.get("strict_extraction_coverage_gate") is False)
        checklist=checklist_text(gap_review)
    # Keep the actual case narrative in front, with the actionable checklist immediately after.
    summary=re.search(r"(?im)^#{1,2}\s+(?:\d+[.)]\s*)?(?:executive summary|overview|summary)\b[^\n]*$",display)
    if checklist and summary:
        next_section=re.search(r"(?m)^#{1,2}\s+[^\n]+$",display[summary.end():])
        split=summary.end()+next_section.start() if next_section else len(display)
        lines.extend([display[:split].rstrip(),"",*checklist,display[split:].lstrip(),""])
    else:
        lines.extend([*checklist,display,""])
    from evidence_relationships import diagram_text
    lines.extend(diagram_text(ledger.get("evidence_relationships") or {}))
    if consistency:
        lines.append("## Request-status consistency review")
        for finding in consistency:lines.append(f"Request {finding['request_item']}: {finding['reason']}")
        lines.append("Original model status and reconciliation row are preserved in the JSON ledger.")
    discovery=ledger.get("discovery_inventory") or {}
    if discovery.get("signals") or discovery.get("people_candidates"):
        lines.extend(["## Additional evidence discovery leads",discovery["scope"]])
        for title,key,columns in [
            ("People and roles to verify","people_candidates",["Name candidate","Source wording","Source citation","Qualification"]),
            ("Incomplete fields and additional record references","signals",["Potential issue","Source wording","Source citation","Qualification"])]:
            rows=discovery.get(key,[])
            if not rows:continue
            lines.append("### "+title)
            lines.append("| "+" | ".join(columns)+" |");lines.append("|---|---|---|---|")
            for row in rows[:200]:
                values=[row.get("name_candidate",row.get("kind")),row["quote"],row["source_id"]+", "+row["locator"],row["qualification"]]
                lines.append("| "+" | ".join(str(x).replace("|",r"\|").replace("\n"," ") for x in values)+" |")
            if len(rows)>200:lines.append(f"Additional {len(rows)-200} entries retained in the evidence ledger.")
    chronologies=ledger.get("event_timelines") or {}
    if any(chronologies.get(k) for k in ("underlying_events","records_investigation","dates_for_review")):
        lines.extend(["## Evidence-linked timelines",chronologies["scope"]])
        def safe_cell(x):return str(x or "").replace("|",r"\|").replace("\n"," ")
        for key,title in [("underlying_events","Underlying events"),("records_investigation","Public records investigation"),("dates_for_review","Other dated material requiring review")]:
            rows=chronologies.get(key,[])
            lines.extend(["### "+title,f"{len(rows)} date mentions."])
            if not rows:continue
            lines.extend(["| Date | Event / significance | Source context | Source citation |", "|---|---|---|---|"])
            for row in rows[:250]:
                lines.append("| "+" | ".join(safe_cell(x) for x in [row["date"] or row["date_text"],row["event"],row["context"],row["source_id"]+", "+row["locator"]])+" |")
            if len(rows)>250:lines.append(f"Additional {len(rows)-250} dated entries retained in the complete JSON ledger; not omitted from the evidence inventory.")
    temporal=ledger.get("temporal_obligations_screen") or {}
    if temporal.get("findings"):
        lines.extend(["## Contract term and renewal follow-up",temporal["scope"],f"Assessment date: {temporal['as_of']}"])
        for finding in temporal["findings"]:
            lines.append(f"### {finding['contract_identifier']} — {finding['kind']} {finding['date']}")
            lines.append(finding["status"])
            clause=finding["clause"];lines.append(f"Source clause: “{clause['quote']}” ({clause['source_id']}, {clause['locator']})")
            for item in finding["automatic_renewal_language"]:
                lines.append(f"Automatic-renewal wording: “{item['quote']}” ({item['source_id']}, {item['locator']})")
            for candidate in finding["renewal_candidates"]:
                h=candidate["heading"];ref=candidate["contract_reference"]
                lines.append(f"Related candidate: “{h['quote']}” ({h['source_id']}, {h['locator']}); contract reference {ref['locator']}")
            lines.extend([finding["qualification"],finding["followup"],""])
    lines.append("EVIDENCE COVERAGE")
    coverage=ledger.get("report_coverage")
    if coverage:
        lines.extend([coverage["scope_note"],
                      f"Files not considered: {coverage['not_considered_files']}; partial or flagged files: {coverage['partial_or_flagged_files']}",
                      "EXCLUDED FILES, PAGES AND REVIEW FLAGS"])
        for row in coverage["documents"]:
            if row["status"]=="EXTRACTED TEXT INCLUDED IN COMPLETED AI BATCHES" and not row["not_in_final_selected_original_evidence"]:
                continue
            lines.append(row["file"]+" | "+row["status"])
            if row["reason_if_not_considered"]:lines.append(row["reason_if_not_considered"])
            if row["excluded_or_unprocessed_locators"]:lines.append("Excluded or unprocessed: "+", ".join(row["excluded_or_unprocessed_locators"]))
            for issue in row.get("batch_issues",[]):
                lines.append(f"{issue['locator']} | {issue['reason']}")
            for flag in row["review_flags"]:
                lines.append(f"{flag['locator']} | {flag['reason']} | extracted text included in completed batch: {flag['text_in_completed_batch']}")
            if row["not_in_final_selected_original_evidence"]:
                lines.append("Not in final selected original evidence: "+", ".join(row["not_in_final_selected_original_evidence"]))
    m=ledger.get("manifest",{})
    lines.append(f"Planned production units: {m.get('planned_units','unknown')} / {m.get('production_units','unknown')}")
    lines.append(f"All planned batches reported: {ledger.get('all_planned_batches_reported','unknown')}")
    lines.append(f"Strict extraction coverage gate: {ledger.get('strict_extraction_coverage_gate','unknown')}")
    lines.append("Source inventory (identifier | file | role | extraction status)")
    for d in m.get("documents",[]):
        lines.append(" | ".join(str(d.get(k,"")) for k in ("id","path","role","status")))
    group_drafts=limited.get("group_draft_coverage") or []
    if any(g["mode"]=="EXCERPTS ONLY" for g in group_drafts):
        lines.extend(["","GROUP DRAFT CONTEXT COVERAGE",
                      "Original group drafts and included line numbers are retained in the JSON ledger. Group drafts are unverified leads."])
        for group in group_drafts:
            lines.append(f"Group {group['group']} | {group['mode']} | {group['included_lines']} of {group['total_lines']} lines included; {group['omitted_lines']} omitted")
    identifier_coverage=limited.get("request_identifier_coverage") or []
    if identifier_coverage:
        lines.extend(["","REQUESTED IDENTIFIER COVERAGE",
                      "Exact matches are candidates, not proof of responsiveness or absence."])
        for row in identifier_coverage:
            lines.append(f"{row['identifier']} | {row['status']} | {row['selected_units']} of {row['candidate_units']} exact candidate units selected")
    links=[p for p in limited.get("selection_provenance",[]) if p.get("linked_from")]
    if links:
        lines.extend(["","CANDIDATE RELATIONSHIPS IN TARGETED SYNTHESIS",
                      "Shared identifiers are retrieval leads, not verified factual relationships."])
        for link in links:
            source,parent=link["source"],link["linked_from"]
            lines.append(f"{parent['source_id']} | {parent['locator']} -> {source['source_id']} | {source['locator']} | shared identifier: {link['shared_identifier']} | hop {link['hops']}")
    lines.extend(["","CITATION LOCATOR REVIEW — NOT FACTUAL VALIDATION"])
    if review:
        lines.append(f"{review.get('status','unknown')}; citations: {review.get('count','unknown')}; unresolved: {review.get('unresolved','unknown')}")
        for ref in review.get("references",[]):
            lines.append(("Batch "+str(ref["batch"])+" | " if "batch" in ref else "")+" | ".join(str(ref.get(k,"")) for k in ("source_id","locator","status")))
    lines.append("Citation syntax and locator existence do not establish accuracy, quotation fidelity or legal entailment.")
    statutory=ledger.get("louisiana_statutory_screen")
    if statutory:
        lines.extend(["","LOUISIANA STATUTORY ISSUE SPOTTING — NOT LEGAL DETERMINATIONS",
                      statutory.get("scope",""),statutory.get("limitations","")])
        for check in statutory.get("checks",[]):
            lines.extend(["",check["authority"]+" — "+check["title"],check["url"],check["review_question"],check["status"]])
            lines.extend(x["source_id"]+" | "+x["locator"] for x in check["candidate_locations"])
    text="\n".join(lines)
    if len(text)>MAX_CHARS:
        raise ValueError("Draft export exceeds size limit; use JSON evidence ledger")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]",text):
        raise ValueError("Unsupported control characters; use JSON evidence ledger")
    return text

def compact_review_appendices(text):
    lines=text.splitlines();out=[];i=0
    while i<len(lines):
        line=lines[i]
        if line=="CITATION LOCATOR REVIEW — NOT FACTUAL VALIDATION":
            out.append(line);i+=1
            while i<len(lines) and lines[i]!="LOUISIANA STATUTORY ISSUE SPOTTING — NOT LEGAL DETERMINATIONS":
                if not lines[i].endswith(" | LOCATOR FOUND"):out.append(lines[i])
                i+=1
            out.append("See the JSON ledger for full per-citation locator results.")
            continue
        if line=="LOUISIANA STATUTORY ISSUE SPOTTING — NOT LEGAL DETERMINATIONS":
            out.append(line);i+=1;unassessed=[]
            while i<len(lines):
                if re.match(r"^La\. R\.S\. ",lines[i]) and i+3<len(lines) and lines[i+3]=="NO KEYWORD CANDIDATE - NOT ASSESSED":
                    unassessed.append(lines[i].split(" — ",1)[0]);i+=4;continue
                out.append(lines[i]);i+=1
            if unassessed:out.append("No keyword candidate identified (not assessed): "+"; ".join(unassessed)+". Full statutory screening questions and links remain in the JSON ledger.")
            continue
        out.append(line);i+=1
    return "\n".join(out)

def export_docx(text,source_names=None,visuals=None):
    from ai_report_render import render_docx
    return render_docx(compact_review_appendices(text),source_names,visuals)

def export_pdf(text,source_names=None,visuals=None):
    from ai_report_render import render_pdf
    return render_pdf(compact_review_appendices(text),source_names,visuals)

def export(ledger,kind):
    text=report_text(ledger)
    if kind in ("docx","pdf"):
        names={d["id"]:d["path"] for d in ledger.get("manifest",{}).get("documents",[])}
        from report_visuals import visuals_for
        figures=visuals_for(ledger,names)
        return (export_docx if kind=="docx" else export_pdf)(text,names,figures)
    if kind=="md":return text.encode("utf-8")
    raise ValueError("Unsupported report export format")
