"""Bounded draft exports. The JSON ledger remains the complete supporting artifact."""
import io, re

MAX_CHARS=500000

def calibrated_draft(draft):
    """Do not turn record identification into a certification of completeness.
    The original model wording remains unchanged in the JSON ledger.
    """
    import re
    value=re.sub(r"\*\*fully produced\*\*", "**Record identified; completeness unverified**",draft,flags=re.I)
    value=re.sub(r"(?i)\bFully produced based on (?:the )?supplied record identification\.",
                 "Record identified in the supplied production; completeness unverified.",value)
    return value

def report_text(ledger):
    lines=["PROREC | AI INVESTIGATIVE DRAFT",
           "Independent source and legal verification required.",
           str(ledger.get("global_status","NOT ASSESSED")),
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
    if display!=draft:lines.append("Production status wording is qualified to avoid treating a matching record as verified completeness; original model wording is retained in the JSON ledger.")
    lines.extend([display,""])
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

def export_docx(text,source_names=None):
    from ai_report_render import render_docx
    return render_docx(compact_review_appendices(text),source_names)

def export_pdf(text):
    import fitz
    # Bounded text-only PDF, no HTML parsing or automatic table layout.
    font=fitz.Font("cjk")
    size=10
    with fitz.open() as doc:
        page=None; y=0
        def emit(line):
            nonlocal page,y
            if page is None or y>744:
                if len(doc)>=600:raise ValueError("PDF page limit exceeded; use Word or JSON")
                page=doc.new_page(width=612,height=792);y=48
            if line:
                writer=fitz.TextWriter(page.rect)
                writer.append((42,y),line,font=font,fontsize=size)
                writer.write_text(page)
            y+=14
        for raw in text.splitlines():
            line=raw.expandtabs(4)
            if any(not font.has_glyph(ord(c)) for c in line):
                raise ValueError("Unsupported PDF glyph; use Word or JSON")
            if not line:emit("");continue
            while line:
                if font.text_length(line,fontsize=size)<=528:
                    emit(line);break
                lo,hi=1,min(len(line),200)
                while lo<hi:
                    mid=(lo+hi+1)//2
                    if font.text_length(line[:mid],fontsize=size)<=528:lo=mid
                    else:hi=mid-1
                split=line.rfind(" ",0,lo+1)
                n=split+1 if split>0 else lo
                emit(line[:n]);line=line[n:]
        return doc.tobytes(garbage=3,deflate=True)

def export(ledger,kind):
    text=report_text(ledger)
    if kind=="docx":return export_docx(text,{d["id"]:d["path"] for d in ledger.get("manifest",{}).get("documents",[])})
    if kind=="pdf":return export_pdf(text)
    if kind=="md":return text.encode("utf-8")
    raise ValueError("Unsupported report export format")
