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
    from report_focus import model_tables,table_kind
    # Limit cell rewrite to exact status atoms in reconciliation tables.
    for _,_,header,rows in model_tables(value):
        if table_kind(header)!="reconciliation":continue
        col=next((i for i,h in enumerate(header) if "status" in h.casefold()),None)
        if col is None:continue
        for line,cells in rows:
            if cells[col].strip("* ").casefold()=="fully produced":
                from ai_report_render import replace_table_cell
                value=value.replace(line,replace_table_cell(line,col,"Record identified; completeness unverified"),1)
    return value

def qualify_limited_display(draft):
    """Re-label model statuses in displayed draft, preserving explicitly quoted text.
    Original response remains verbatim in the evidence ledger/workbook.
    """
    chunks=re.split(r'(“[^”]*”|"[^"\n]*"|\[Source:[^\]]+\])',draft,flags=re.I)
    for i in range(0,len(chunks),2):
        v=chunks[i]
        # Only exact all-caps model status tokens; no change to source quotations.
        v=re.sub(r"\bNO RESPONSIVE DOCUMENT IDENTIFIED\b|\bNOT PRODUCED\b","NOT LOCATED IN REVIEWED EVIDENCE — OVERALL STATUS UNKNOWN",v)
        v=re.sub(r"\bPARTIALLY PRODUCED\b","POTENTIAL PARTIAL COVERAGE IN REVIEWED EVIDENCE",v)
        v=re.sub(r"(?im)^((?:#+\s*)?(?:Established gaps|Outstanding records)) in (?:the )?supplied packet",r"\1 in reviewed evidence only",v)
        # Qualify scope nouns in model narrative rather than guessing facts.
        v=re.sub(r"(?i)\b(?:the |this )?(?:supplied|production) packet\b","the reviewed subset",v)
        chunks[i]=v
    return "".join(chunks)

def report_text(ledger):
    from batch_review_report import applicable,build
    batch_pack=(ledger.get("batch_review_package") or build(ledger)) if applicable(ledger) else None
    illustrative=bool(ledger.get("illustrative_preview"))
    row_type="curated" if illustrative else "model"
    lines=["PROREC | PUBLIC RECORDS INVESTIGATION",
           ("Curated demonstration • All records fictional; independent verification required." if illustrative else "AI-assisted draft • Independent source and legal verification required."),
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
        lines.extend(["FOCUSED INITIAL REVIEW — NOT GLOBAL FINDINGS" if limited.get("focused_initial_review") else "LIMITED CROSS-GROUP DRAFT — NOT GLOBAL FINDINGS",
                      f"Selected {cov.get('selected_units','unknown')} of {cov.get('total_units','unknown')} production evidence units.",
                      "Omitted evidence may be responsive. Do not rely on global absence or fulfillment conclusions; unselected records may not have model-generated summaries.",""])
    if not isinstance(draft,str) or not draft.strip():
        draft=ledger.get("fallback_report")
        review=ledger.get("fallback_citation_review")
        batch_review=ledger.get("batch_only_review") or {}
        if batch_pack:
            lines=["PROREC | PUBLIC RECORDS INVESTIGATION","Investigative review • selected batch-local AI statements and local evidence checks",
                f"Scope: {batch_review['reported_batches']} of {batch_review['planned_batches']} batches reported; {batch_review['reported_units']} of {batch_review['production_units']} usable production units. No final AI synthesis. Verify original evidence; no overall absence, fulfillment or legal conclusion.",""]
        else:
            lines.extend(["BATCH-LOCAL DRAFTS ONLY — NOT GLOBAL FINDINGS","",])
            if batch_review:
                lines.extend([f"All-batch reading: {batch_review['reported_batches']} of {batch_review['planned_batches']} batches reported; {batch_review['reported_units']} of {batch_review['production_units']} usable production units in successfully reported batches.",batch_review["scope"],"Every batch draft is retained in the evidence workbook and JSON ledger.",""])
    deliveries=ledger.get("delivery_register") or {}
    if deliveries.get("rows"):
        lines.extend(["## Reported delivery register (user supplied)",deliveries["scope"],f"{deliveries['receipt_lead_count']} exact reported receipt lead groups; not confirmed deliveries."])
        for row in deliveries["rows"][:25]:
            lines.append(f"• Version {row['version']} | {row['custodian'] or 'Unknown custodian'} | {row['request_ref'] or 'Unknown request'} | {row['date'] or 'Unknown date'} {row['timezone']} | {row['kind']} | {row['qualification']}. Files: "+", ".join(f["path"] for f in row["files"])+". Basis: "+" ".join(row["basis"].split()))
        lines.extend(["Complete register and separate receipt lead groups in workbook/ledger.",""])
    if ledger.get("portable_history_warning"):lines.append(ledger["portable_history_warning"])
    history=ledger.get("portable_continuation") or {}
    if history:
        lines.extend(["## Saved matter continuation — historical comparison",history["scope"],f"Prior version {history['prior_version']}; saved {history['prior_saved_at']}; prior cutoff {history.get('prior_cutoff') or 'unknown'}.",
                      "; ".join(f"{state}: {count}" for state,count in history["file_counts"].items()) or "No prior source inventory."])
        for row in history["files"][:30]:lines.append("• "+row["path"]+" — "+row["status"])
        lines.append("Prior request anchors: "+"; ".join(f"{state}: {count}" for state,count in history["anchor_counts"].items()))
        if history.get("older_versions"):lines.append(f"{len(history['older_versions'])} earlier version comparisons retained in the workbook and ledger; no prior unresolved observation is erased.")
        lines.append("Full file comparison and prior/current draft labels are retained in the workbook and JSON ledger. Historical references are not current citations.")
        lines.append("")
    if (ledger.get("matter_context") or {}).get("fields"):
        from matter_context import display_rows
        lines.extend(["## Matter details (user supplied)", "Unverified context, not documentary evidence."])
        for label,value in display_rows(ledger["matter_context"]["fields"]):
            lines.append(label+": "+" ".join(value.split()))
        lines.append("")
    if batch_pack and not draft:draft=batch_pack["draft"]
    if not isinstance(draft,str) or not draft.strip():
        raise ValueError("No investigative draft available; download the evidence ledger instead")
    comparison=ledger.get("batch_comparison_display")
    display=batch_pack["draft"] if batch_pack else calibrated_draft(comparison or draft)
    partial=bool(limited.get("report")) or bool(ledger.get("batch_only_review")) or ledger.get("strict_extraction_coverage_gate") is False
    if partial and not batch_pack:
        lines.extend(["REVIEWED EVIDENCE ONLY — all absence/production language below describes evidence actually reviewed, never unselected, unreadable, excluded or missing originals. Overall request fulfillment remains undetermined.",""])
    consistency=ledger.get("status_consistency_review") or []
    if consistency and not batch_pack:
        from report_consistency import qualify_statuses
        display=qualify_statuses(display,[f for f in consistency])
    if partial and not batch_pack:display=qualify_limited_display(display)
    if comparison and not batch_pack:lines.append("The principal comparison summarizes exact batch request-row matches locally. Original model drafts remain in the workbook and JSON ledger.")
    elif display!=draft and not batch_pack:lines.append("Production status wording is qualified to avoid treating a matching record as verified completeness; original model wording is retained in the JSON ledger.")
    from report_focus import focus_draft,is_large
    focused=bool(batch_pack) or is_large(ledger,draft)
    if focused and not batch_pack:
        focus=focus_draft(display,ledger.get("manifest",{}).get("documents",[]));display=focus["draft"]
        lines.extend(["FOCUSED REPORT — detailed evidence workbook and JSON ledger retain the original drafts, all available source summaries and full review detail.",focus["scope"]])
    item_review=ledger.get("request_item_review") or {}
    diagnostic_start=len(lines)
    if item_review.get("candidate_count"):
        row_summary=("No final consolidated model draft; batch-level mapping only." if batch_pack else f"{item_review['model_reconciliation_rows']} {row_type} reconciliation rows in the principal {row_type} draft.")
        lines.extend(["REQUEST ITEM COVERAGE CHECK",f"{item_review['candidate_count']} numbered candidates detected ({item_review.get('request_item_candidate_count',item_review['candidate_count'])} possible request items; {item_review.get('context_item_candidate_count',0)} context/heading candidates); {row_summary} {item_review['status']}.",item_review["scope"],"Open the Numbered request candidates sheet for the source-linked item checklist.",""])
        if "mapped_item_candidates" in item_review:lines.append(f"{item_review['mapped_item_candidates']} request candidates linked to a unique exact-source {row_type} row; {item_review['unmapped_item_candidates']} require item-level review. A row link is not a completeness finding.")
        if "observed_batch_rows" in item_review:lines.append(f"{item_review['observed_batch_rows']} batch-local model rows observed; {item_review['comparison_item_groups']} exact comparison groups. Those counts do not establish one-to-one coverage.")
    if item_review.get("rows_without_numbered_anchor"):lines.append(f"{item_review['rows_without_numbered_anchor']} reconciliation rows lack a recognized numbered-item anchor; some may concern unnumbered request text.")
    if item_review.get("unmapped_item_candidates") and not ledger.get("local_only_review"):
        missing=[r for r in item_review.get("items",[]) if r.get("item_role_hint")=="request item candidate" and not r.get("model_row_candidates")]
        if missing:
            lines.extend(["Independent request source review (not model findings):", "Unmapped items require citation review; no record is deemed missing by this check."])
            for r in missing[:8]:
                excerpt=str(r.get("text","")).replace("\n"," ")
                short=excerpt[:220]+("…" if len(excerpt)>220 else "")
                lines.append(f"- Item {r['marker']}: {short} [Source: {r['source_id']} | Locator: {r['locator']}]. "+(" ".join(r.get("mapping_review_reasons",[])) or "No unique model row link established."))
            if len(missing)>8:lines.append(f"{len(missing)-8} more candidates in the complete evidence workbook.")
    diagnostics=lines[diagnostic_start:] if batch_pack else []
    if batch_pack:del lines[diagnostic_start:]
    from production_gaps import production_gaps,checklist_text
    checklist=checklist_text(batch_pack["gap_review"]) if batch_pack else []
    if not batch_pack and (ledger.get("global_report_candidate") or limited.get("report")):
        gap_review=ledger.get("production_gap_review") or production_gaps(draft,limited=not bool(ledger.get("global_report_candidate")) or ledger.get("strict_extraction_coverage_gate") is False)
        if focused:
            # Keep category counts and prioritize actionable gap rows. Full checklist is in workbook.
            shown=[];remaining=18
            for group in gap_review.get("groups",[]):
                n=len(group["items"]);take=min(n,remaining);remaining-=take
                if take:shown.append(dict(group,title=group["title"]+f" ({n} total)",items=group["items"][:take]))
            gap_count=sum(len(g["items"]) for g in gap_review.get("groups",[]))
            if gap_count>18:
                gap_review=dict(gap_review,groups=shown,scope=gap_review["scope"]+f" Showing 18 of {gap_count} items. Category counts: "+"; ".join(f"{g['title']}: {len(g['items'])}" for g in gap_review["groups"])+". Full checklist in the evidence workbook.")
        checklist=checklist_text(gap_review)
    # Keep the actual case narrative in front, with the actionable checklist immediately after.
    summary=re.search(r"(?im)^#{1,2}\s+(?:\d+[.)]\s*)?(?:executive summary|executive assessment|overview|summary)\b[^\n]*$",display)
    if checklist and summary:
        next_section=re.search(r"(?m)^#{1,2}\s+[^\n]+$",display[summary.end():])
        split=summary.end()+next_section.start() if next_section else len(display)
        lines.extend([display[:split].rstrip(),"",*checklist,display[split:].lstrip(),""])
    else:
        lines.extend([*checklist,display,""])
    revision=ledger.get("revision_review") or {}
    if revision:
        lines.extend(["## Supplemental production comparison",
            f"{revision['inherited_file_count']} previous files carried forward; {len(revision['added_files'])} newly indexed files. {revision['exact_request_matches']} uniquely matching request descriptions compared.",
            revision["scope"]])
        anchored=revision.get("anchor_comparison") or {}
        if anchored:
            lines.append(anchored["scope"])
            lines.append("Original request anchor log: "+("; ".join(f"{k}: {v}" for k,v in anchored["counts"].items()) or "No comparable numbered anchors."))
            if not anchored["prior_inventory_available"]:lines.append("Prior request inventory unavailable; new findings cannot be compared to a verified baseline.")
            lines.append("Full original-anchor comparison and preserved prior/current draft labels are in the Revision anchor log workbook sheet and ledger.")
        if revision["added_files"]:
            lines.append("New indexed files: "+", ".join(revision["added_files"][:20])+(f"; {len(revision['added_files'])-20} more in evidence workbook/ledger" if len(revision["added_files"])>20 else ""))
        if revision["changes"]:
            lines.extend(["| Matching requested record | Prior model label | Current model label | Current source citations |","|---|---|---|---|"])
            for row in revision["changes"][:30]:
                lines.append("| "+" | ".join(str(v).replace("|",r"\|").replace("\n"," ") for v in (row["requested"],row["old_status"],row["new_status"],row["new_citations"]))+" |")
            if len(revision["changes"])>30:lines.append("Additional changed labels retained in evidence workbook and ledger.")
        elif revision["prior_draft_available"]:lines.append("No changed labels extracted for uniquely matching request wording; this does not establish resolution or absence.")
        else:lines.append("No prior consolidated reconciliation is available for comparison.")
    if ledger.get("local_screening_scope"):lines.append(ledger["local_screening_scope"])
    finance=ledger.get("financial_review") or {}
    if finance.get("findings"):
        lines.extend(["## Financial and transaction review leads",finance["scope"]])
        labels={"positive_entries":"Positive register entries","negative_entries":"Negative register entries","signed_register_total":"Net recognized signed entries","labeled_invoice_amount":"Labeled invoice amount","delta_register_total_minus_invoice":"Difference from labeled invoice"}
        for row in finance["findings"][:(15 if focused else 50)]:
            lines.extend(["### "+row["kind"]+" | Invoice "+row["invoice_id"],row["summary"]])
            if row["amounts"]:lines.append("; ".join(labels.get(k,k)+": "+str(v) for k,v in row["amounts"].items())+".")
            lines.append("Sources: "+"; ".join(f"[Source: {ref['source_id']} | Locator: {ref['locator']}]" for ref in row["references"][:12]))
        if len(finance["findings"])>(15 if focused else 50):lines.append("Additional financial leads and every recognized reference are retained in the evidence workbook and ledger.")
    procurement=ledger.get("procurement_review") or {}
    if procurement.get("findings"):
        lines.extend(["## Procurement chronology review leads",procurement["scope"]])
        for row in procurement["findings"][:(15 if focused else 50)]:
            lines.extend(["### "+row["kind"]+" | "+row["order_id"],
                          f"Stated order date {row['order_date']}; related approval date {row['approval_date']} ({row['calendar_days']} calendar days later). {row['link_basis']}."])
            if row["earlier_or_same_day_approvals"]:lines.append("Counterevidence: "+ "; ".join(a["record_id"]+" "+a["date"] for a in row["earlier_or_same_day_approvals"]))
            lines.append(row["qualification"]);lines.append("Sources: "+"; ".join(f"[Source: {ref['source_id']} | Locator: {ref['locator']}]" for ref in row["references"][:12]))
        if len(procurement["findings"])>(15 if focused else 50):lines.append("Additional procurement chronology leads retained in the evidence workbook and ledger.")
    repeated=ledger.get("repeated_evidence_review") or {}
    if repeated.get("file_group_count") or repeated.get("text_group_count"):
        lines.extend(["## Repeated record-content leads",repeated["scope"],
                      f"{repeated['file_group_count']} identical-file groups; {repeated['text_group_count']} repeated extracted-text groups."])
        for row in repeated.get("identical_file_groups",[])[:10]:
            lines.append("Identical file bytes: "+", ".join(row["source_ids"][:12]))
        for row in repeated.get("repeated_text_groups",[])[:10]:
            lines.append(f"Repeated extracted text ({row['unit_count']} locators): "+"; ".join(f"[Source: {r['source_id']} | Locator: {r['locator']}]" for r in row["records"][:8]))
        if repeated["file_group_count"]>10 or repeated["text_group_count"]>10:lines.append("Additional repeated content locations retained in the evidence workbook and ledger.")
    from evidence_relationships import diagram_text
    lines.extend(diagram_text(ledger.get("evidence_relationships") or {},limit=10 if focused else 25))
    if consistency:
        lines.append("## Request-status consistency review")
        for finding in consistency:lines.append(f"Request {finding['request_item']}: {finding['reason']}")
        lines.append("Original model status and reconciliation row are preserved in the JSON ledger.")
    visual=ledger.get("pdf_layout_review") or {}
    if visual.get("observations"):
        observations=visual["observations"];lines.extend(["## Visual-page review candidates",visual["scope"],
            f"{len(observations)} candidate regions. These observations were generated locally from PDF layout, not quoted by the AI.",
            "| Candidate | Original source page | Observation | Qualification |","|---|---|---|---|"])
        for row in observations[:(20 if focused else 100)]:
            values=[row["kind"],row["source_id"]+", "+row["layout_locator"],row["observation"],row["qualification"]]
            lines.append("| "+" | ".join(str(x).replace("|",r"\|").replace("\n"," ") for x in values)+" |")
        if len(observations)>(20 if focused else 100):lines.append("Additional candidate regions are retained in the evidence workbook and ledger.")
        if visual.get("additional_candidates"):lines.append(f"{visual['additional_candidates']} further shape candidates exceeded the per-page review cap; inspect original pages.")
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
            for row in rows[:(20 if focused else 200)]:
                values=[row.get("name_candidate",row.get("kind")),row["quote"],row["source_id"]+", "+row["locator"],row["qualification"]]
                lines.append("| "+" | ".join(str(x).replace("|",r"\|").replace("\n"," ") for x in values)+" |")
            if len(rows)>(20 if focused else 200):lines.append(f"Additional {len(rows)-(20 if focused else 200)} entries retained in the evidence workbook and ledger.")
    chronologies=ledger.get("event_timelines") or {}
    if any(chronologies.get(k) for k in ("underlying_events","records_investigation","dates_for_review")):
        lines.extend(["## Evidence-linked timelines",chronologies["scope"]])
        def safe_cell(x):return str(x or "").replace("|",r"\|").replace("\n"," ")
        for key,title in [("underlying_events","Underlying events"),("records_investigation","Public records investigation"),("dates_for_review","Other dated material requiring review")]:
            if focused and key=="dates_for_review":
                count=len(chronologies.get(key,[]))
                if count:lines.append(f"{count} other dated mentions, including request scope dates and uncertain events, remain in the detailed evidence workbook and JSON ledger rather than the principal chronology.")
                continue
            rows=chronologies.get(key,[])
            lines.extend(["### "+title,f"{len(rows)} date mentions."])
            if not rows:continue
            lines.extend(["| Date | Event / significance | Source context | Source citation |", "|---|---|---|---|"])
            for row in rows[:(20 if focused else 250)]:
                lines.append("| "+" | ".join(safe_cell(x) for x in [row["date"] or row["date_text"],row["event"],row["context"],row["source_id"]+", "+row["locator"]])+" |")
            if len(rows)>(20 if focused else 250):lines.append(f"Additional {len(rows)-(20 if focused else 250)} dated entries retained in the complete evidence workbook and JSON ledger.")
    temporal=ledger.get("temporal_obligations_screen") or {}
    if temporal.get("findings"):
        lines.extend(["## Contract term and renewal follow-up",temporal["scope"],f"Assessment date: {temporal['as_of']}"])
        for finding in temporal["findings"][:(10 if focused else len(temporal["findings"]))]:
            lines.append(f"### {finding['contract_identifier']} — {finding['kind']} {finding['date']}")
            lines.append(finding["status"])
            clause=finding["clause"];lines.append(f"Source clause: “{clause['quote']}” ({clause['source_id']}, {clause['locator']})")
            for item in finding["automatic_renewal_language"][:(3 if focused else None)]:
                lines.append(f"Automatic-renewal wording: “{item['quote']}” ({item['source_id']}, {item['locator']})")
            for candidate in finding["renewal_candidates"][:(3 if focused else None)]:
                h=candidate["heading"];ref=candidate["contract_reference"]
                lines.append(f"Related candidate: “{h['quote']}” ({h['source_id']}, {h['locator']}); contract reference {ref['locator']}")
            if focused and (len(finding["automatic_renewal_language"])>3 or len(finding["renewal_candidates"])>3):lines.append("Additional related clauses and candidate records retained in JSON ledger.")
            lines.extend([finding["qualification"],finding["followup"],""])
    if focused and len(temporal.get("findings",[]))>10:lines.append(f"{len(temporal['findings'])-10} additional temporal leads retained in the JSON ledger.")
    if batch_pack:
        lines.extend(["## Request citation and coverage diagnostics",*diagnostics])
        stats=batch_pack["diagnostics"]
        lines.append(f"Selected {stats['selected_narrative']} complete source-linked statements, {stats['selected_inventory']} model inventory summaries and {stats['selected_gap_rows']} batch-local follow-up rows. All unselected, unanchored and unresolved model statements remain in the full drafts.")
    lines.append("EVIDENCE COVERAGE")
    coverage=ledger.get("report_coverage")
    if coverage:
        lines.extend([coverage["scope_note"],
                      f"Files not considered: {coverage['not_considered_files']}; partial or flagged files: {coverage['partial_or_flagged_files']}",
                      "EXCLUDED FILES, PAGES AND REVIEW FLAGS"])
        exceptions=[row for row in coverage["documents"] if row["status"]!="EXTRACTED TEXT INCLUDED IN COMPLETED AI BATCHES" or row["not_in_final_selected_original_evidence"]]
        if focused and len(exceptions)>15:lines.append(f"Showing 15 of {len(exceptions)} files requiring coverage review; all exact exceptions are in the workbook and ledger.")
        for row in exceptions[:(15 if focused else len(exceptions))]:
            lines.append(row["file"]+" | "+row["status"])
            if row["reason_if_not_considered"]:lines.append(row["reason_if_not_considered"])
            if row["excluded_or_unprocessed_locators"]:lines.append("Excluded or unprocessed: "+", ".join(row["excluded_or_unprocessed_locators"][:(10 if focused else None)]))
            for issue in row.get("batch_issues",[])[:(5 if focused else None)]:
                lines.append(f"{issue['locator']} | {issue['reason']}")
            for flag in row["review_flags"][:(5 if focused else None)]:
                lines.append(f"{flag['locator']} | {flag['reason']} | extracted text included in completed batch: {flag['text_in_completed_batch']}")
            if row["not_in_final_selected_original_evidence"]:
                lines.append("Not in final selected original evidence: "+", ".join(row["not_in_final_selected_original_evidence"][:(10 if focused else None)]))
    if focused:lines.append("All exact per-page coverage exceptions, unprocessed locators and selection omissions are retained in the evidence workbook and ledger.")
    m=ledger.get("manifest",{})
    lines.append(f"Planned production units: {m.get('planned_units','unknown')} / {m.get('production_units','unknown')}")
    lines.append(f"All planned batches reported: {ledger.get('all_planned_batches_reported','unknown')}")
    lines.append(f"Strict extraction coverage gate: {ledger.get('strict_extraction_coverage_gate','unknown')}")
    lines.append("Source inventory (identifier | file | role | extraction status)")
    for d in m.get("documents",[])[:(25 if focused else None)]:
        lines.append(" | ".join(str(d.get(k,"")) for k in ("id","path","role","status")))
    if focused and len(m.get("documents",[]))>25:lines.append(f"Showing 25 of {len(m['documents'])} indexed files; all files are in the evidence workbook and JSON ledger.")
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
        if focused and len(identifier_coverage)>25:lines.append(f"{len(identifier_coverage)-25} additional identifiers retained in the ledger.")
        for row in identifier_coverage[:(25 if focused else None)]:
            lines.append(f"{row['identifier']} | {row['status']} | {row['selected_units']} of {row['candidate_units']} exact candidate units selected")
    links=[p for p in limited.get("selection_provenance",[]) if p.get("linked_from")]
    if links:
        lines.extend(["","CANDIDATE RELATIONSHIPS IN TARGETED SYNTHESIS",
                      "Shared identifiers are retrieval leads, not verified factual relationships."])
        if focused and len(links)>25:lines.append(f"{len(links)-25} additional retrieval links retained in the ledger.")
        for link in links[:(25 if focused else None)]:
            source,parent=link["source"],link["linked_from"]
            lines.append(f"{parent['source_id']} | {parent['locator']} -> {source['source_id']} | {source['locator']} | shared identifier: {link['shared_identifier']} | hop {link['hops']}")
    lines.extend(["","CITATION LOCATOR REVIEW — NOT FACTUAL VALIDATION"])
    if review:
        lines.append(f"{review.get('status','unknown')}; citations: {review.get('count','unknown')}; unresolved: {review.get('unresolved','unknown')}")
        refs=review.get("references",[])
        if focused:refs=[ref for ref in refs if ref.get("status")!="LOCATOR FOUND"];lines.append("All citation checks, including any additional unresolved references, are retained in the JSON ledger.")
        for ref in refs[:(25 if focused else None)]:
            lines.append(("Batch "+str(ref["batch"])+" | " if "batch" in ref else "")+" | ".join(str(ref.get(k,"")) for k in ("source_id","locator","status")))
    lines.append("Citation syntax and locator existence do not establish accuracy, quotation fidelity or legal entailment.")
    statutory=ledger.get("louisiana_statutory_screen")
    if statutory:
        lines.extend(["","LOUISIANA STATUTORY ISSUE SPOTTING — NOT LEGAL DETERMINATIONS",
                      statutory.get("scope",""),statutory.get("limitations","")])
        for check in statutory.get("checks",[]):
            if focused:
                lines.append(check["authority"]+" — "+check["title"]+" | "+check["status"])
                continue
            lines.extend(["",check["authority"]+" — "+check["title"],check["url"],check["review_question"],check["status"]])
            lines.extend(x["source_id"]+" | "+x["locator"] for x in check["candidate_locations"][:(5 if focused else None)])
            if focused and len(check["candidate_locations"])>5:lines.append("Additional candidate locations in JSON ledger.")
    text="\n".join(lines)
    from investigative_layout import organize
    text=organize(text,ledger)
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
            while i<len(lines) and lines[i]!="LOUISIANA STATUTORY ISSUE SPOTTING — NOT LEGAL DETERMINATIONS" and not re.match(r"^#{1,6}\s",lines[i]):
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
    if kind=="xlsx":
        from evidence_workbook import evidence_workbook
        return evidence_workbook(ledger)
    text=report_text(ledger)
    if kind in ("docx","pdf"):
        names={d["id"]:d["path"] for d in ledger.get("manifest",{}).get("documents",[])}
        from report_visuals import visuals_for
        from batch_review_report import applicable,build
        visual_ledger=dict(ledger,production_gap_review=(ledger.get("batch_review_package") or build(ledger))["gap_review"]) if applicable(ledger) else ledger
        figures=visuals_for(visual_ledger,names)
        return (export_docx if kind=="docx" else export_pdf)(text,names,figures)
    if kind=="md":return text.encode("utf-8")
    raise ValueError("Unsupported report export format")
