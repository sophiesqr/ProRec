"""Seven-section presentation and a conservative original-request review matrix.

This reorganizes the existing draft and local checks; it never adds a model
finding, confirms a record's responsiveness, or infers a custodian's position.
"""
import re
from collections import defaultdict

TITLES=("Executive summary","Production status by request and custodian","Record inventory and substantive timeline",
        "Discrepancies and competing explanations","Procedural timeline and applicable law",
        "Human review and identity index","Targeted follow-up")
SCOPE=("Independent original request-source checklist. Matching a draft row or a citation locator is not verified responsiveness or completeness. "
       "Custodian assertions must be separately checked against the original correspondence; reported delivery notes are not verified receipts. "
       "Identical wording in different request documents remains separate. Unnumbered or compound components may require manual review.")
MARKERS={"REQUEST ITEM COVERAGE CHECK","EVIDENCE COVERAGE","EXCLUDED FILES, PAGES AND REVIEW FLAGS",
         "GROUP DRAFT CONTEXT COVERAGE","REQUESTED IDENTIFIER COVERAGE","CANDIDATE RELATIONSHIPS IN TARGETED SYNTHESIS",
         "CITATION LOCATOR REVIEW — NOT FACTUAL VALIDATION","LOUISIANA STATUTORY ISSUE SPOTTING — NOT LEGAL DETERMINATIONS",
         "Source inventory (identifier | file | role | extraction status)"}

def request_rows(ledger):
    from revision_review import anchored_snapshot
    snap=anchored_snapshot(ledger)
    documents={d["id"]:d.get("path",d["id"]) for d in ledger.get("manifest",{}).get("documents",[]) if "id" in d}
    notes=(ledger.get("delivery_register") or {}).get("rows",[])
    out=[]
    for item in (ledger.get("request_item_review") or {}).get("items",[]):
        if item.get("item_role_hint")!="request item candidate":continue
        key=(item.get("source_id"),item.get("locator"),str(item.get("marker")),item.get("text"))
        row=snap.get(key,{})
        sid=item["source_id"];name=documents.get(sid,sid)
        # Only an explicit exact filename/source ID in user-supplied notes
        # associates a custodian; never resolve by wording or name similarity.
        custodians=sorted({n["custodian"] for n in notes if n.get("custodian") and n.get("request_ref") in (sid,name)})
        out.append({"source_id":sid,"file":name,"locator":item["locator"],"marker":str(item["marker"]),"wording":item["text"],
            "custodian_notes":custodians,"verified_coverage":"Not independently determined",
            "custodian_assertion":"Not separately established by this local check",
            "draft_labels":row.get("labels",[]),
            "review_flags":[item.get("model_mapping_status","Review required")]+list(item.get("mapping_review_reasons",[])),
            "candidate_refs":row.get("checked_candidates",[]),"lexical_refs":item.get("candidate_locations",[])})
    return out

def matrix_text(ledger,limit=18):
    rows=request_rows(ledger)
    if not rows:return ["No numbered request anchors were recognized by the independent checklist. Inspect each original request, including compound and unnumbered components."]
    def cell(v):return " ".join(str(v).split()).replace("|","¦")
    def cites(refs):return "; ".join("[Source: "+r["source_id"]+" | Locator: "+r["locator"]+"]" for r in refs if r.get("source_id") and r.get("locator"))
    lines=["### Independent request-source status matrix",SCOPE,
           "| Request source / item | Requested wording (excerpt) | Verified coverage | Custodian position (separate from coverage) | Draft labels / review flags |",
           "|---|---|---|---|---|"]
    for r in rows[:limit]:
        wording=r["wording"][:300]+("…" if len(r["wording"])>300 else "")
        pos=r["custodian_assertion"]
        if r["custodian_notes"]:pos+="; user-reported custodian(s): "+", ".join(r["custodian_notes"])
        flags="; ".join(r["draft_labels"][:5]+r["review_flags"][:3])
        source=f"{cell(r['file'])} · item {cell(r['marker'])} [Source: {r['source_id']} | Locator: {r['locator']}]"
        # Canonical citation contains a pipe: use escaped delimiter inside the table.
        source=source.replace(" | ",r" \| ")
        refs=cites(r["candidate_refs"][:2]).replace(" | ",r" \| ")
        if refs:flags=cell(flags)+"; checked candidate locators: "+refs
        else:flags=cell(flags)
        lines.append("| "+source+" | "+cell(wording)+" | "+cell(r["verified_coverage"])+" | "+cell(pos)+" | "+flags+" |")
    lines.append(f"{min(limit,len(rows))} of {len(rows)} candidate items shown; full Production status review worksheet retains original wording, draft labels, flags and candidate references.")
    return lines

def heading_kind(title,parent=None):
    t=re.sub(r"^\d+[.)]\s*","",title).casefold()
    if t in ("underlying events","substantive timeline"):return 2
    if t in ("public records investigation","procedural timeline"):return 4
    if "other dated material" in t:return 5
    if "request citation" in t or "coverage diagnostics" in t or title in MARKERS-{"LOUISIANA STATUTORY ISSUE SPOTTING — NOT LEGAL DETERMINATIONS","Source inventory (identifier | file | role | extraction status)"}:return 7
    if "statutory" in t or "procedural" in t or "applicable law" in t or "reported delivery register" in t or "legal framework" in t or "compliance" in t:return 4
    if "follow-up" in t or "follow up" in t or "next steps" in t or "recommend" in t:return 6
    if "human review" in t or "identity" in t or "people and roles" in t or "visual-page" in t or "evidence discovery" in t:return 5
    if "request" in t and any(x in t for x in ("status","reconcil","production","source review","gap","comparison")):return 1
    if "production gaps" in t or "supplemental production comparison" in t:return 1
    if "inventory" in t or "source summar" in t or "underlying events" in t:return 2
    if "discrepanc" in t or "financial" in t or "procurement" in t or "repeated record" in t or "relationship" in t or "investigative narrative" in t:return 3
    if any(x in t for x in ("executive","overview","matter details","saved matter continuation","summary")):return 0
    if "timeline" in t:return 2
    return 7 # preserve unfamiliar sections, do not invent a classification

def organize(text,ledger):
    """Reorder complete display blocks, preserving all existing prose and tables."""
    lines=text.splitlines()
    title=lines[0] if lines else "PROREC | PUBLIC RECORDS INVESTIGATION"
    blocks=defaultdict(list); current=[];cat=0;parent=""
    def flush():
        if current:blocks[cat].append(list(current));current.clear()
    for line in lines[1:]:
        top=re.match(r"^#{1,2}\s+(.+)$",line)
        nested=re.match(r"^###\s+(.+)$",line) if parent=="evidence-linked timelines" else None
        if top or nested or line in MARKERS:
            flush()
            h=(top or nested)[1] if top or nested else line
            cat=heading_kind(h,parent)
            if not nested:parent=h.casefold()
            # Keep the exact former title so existing figure anchors still work.
            current.append("### "+h if top or nested else h)
        else:current.append(line)
    flush()
    # For display only; source-linked principal narrative and audit appendices
    # remain intact. Missing sections are explicit limitations, not findings.
    out=[title,""]
    for i,h in enumerate(TITLES):
        out.extend([f"## {i+1}. {h}"])
        if i==1:out.extend(matrix_text(ledger))
        if i==4 and not blocks[i]:out.append("No separate procedural or applicable-law analysis was recovered from the supplied draft. Review original correspondence and verify the governing authority before any legal conclusion.")
        elif not blocks[i] and i!=1:out.append("No separate supported material was organized here. Consult the original records and full evidence workbook; this does not establish absence.")
        for block in blocks[i]:out.extend(block);out.append("")
    if blocks[7]:
        out.extend(["## Appendices — detailed checks and original unclassified draft material","Scope: review aids and retained draft text; not additional factual findings."])
        for block in blocks[7]:out.extend(block);out.append("")
    return "\n".join(out)
