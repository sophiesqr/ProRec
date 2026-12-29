"""An explicitly scoped, investigator-readable presentation of all-batch drafts.

No model calls or semantic cross-batch conclusions. Preserve source-linked original
model statements, label their batch, and keep uncertain request mappings separate.
The raw batch comparison remains a workbook/ledger diagnostic, not the report.
"""
import re
from collections import defaultdict,Counter
from dify_backend import Evidence
from report_focus import model_tables,table_kind
from source_verification import reference_candidates,verify_report_references,expand_locator
from production_gaps import production_gaps

SCOPE=("Selected statements and document summaries from independently generated batch drafts, organized locally. "
       "Each batch label identifies where the model statement appeared. Production locators were checked only against that batch; "
       "meaning, responsiveness, conflicts and quotation fidelity still require review. No cross-batch AI synthesis or overall "
       "absence, fulfillment, liability or compliance finding. Complete drafts and detailed tables are retained.")

def flat(value):return " ".join(str(value or "").split())
def trim(value,n=220):return flat(value)[:n]+("…" if len(flat(value))>n else "")
def cell(value):return flat(value).replace("|","¦")
def cite(refs):return "; ".join(f"[Source: {r['source_id']} | Locator: {r['locator']}]" for r in refs)

def context(batch,manifest):
    req=[Evidence(r["source_id"],r["locator"],"") for r in manifest.get("request_sources",[]) if r.get("source_id") and r.get("locator")]
    prod=[Evidence(r["source_id"],r["locator"],"") for r in batch.get("sources",[]) if r.get("source_id") and r.get("locator")]
    names={d["id"]:d.get("path",d["id"]) for d in manifest.get("documents",[])}
    prod_index={(e.source_id,e.locator) for e in prod}
    prod_index|={(sid,locs[0]) for sid,l in list(prod_index) if len(locs:=expand_locator(l))==1}
    prod_index|={(sid,l.split("/part:",1)[0]) for sid,l in list(prod_index) if "/part:" in l}
    return req+prod,names,prod_index

def verified(text,ctx,tally):
    """Require every explicit citation in this excerpt to resolve, incl. production."""
    evidence,names,index=ctx
    checks=verify_report_references(text,evidence,names)
    if not checks["count"] or checks["unresolved"]:
        tally["unanchored_or_unresolved"]+=1;return []
    result=[]
    for ref in reference_candidates(text,names):
        for loc in ref["locators"]:
            key=(ref["source_id"],loc)
            if key in index and not any(r["source_id"]==key[0] and r["locator"]==key[1] for r in result):
                result.append({"source_id":key[0],"locator":key[1]})
    if not result:tally["request_only"]+=1
    return result

def category(title,text):
    title=title.casefold()
    if re.search(r"\b(?:limit|scope|method|coverage|caveat|disclaimer|citation validation|statutory issue spotting)\b",title):return None
    if re.search(r"\b(?:follow.up|recommend|next steps|human review|verify|verification)\b",title):return "followup"
    if re.search(r"\b(?:missing|outstanding|gap|partial|redact|withhold|nonproduction)\b",title):return "gap"
    if re.search(r"\b(?:financial|billing|invoice|payment|procurement|contract|discrepanc|inconsisten|counterevidence|chronolog|timeline)\w*\b",title):return "analysis"
    if re.search(r"\b(?:executive summary|key findings|material findings|overview|factual assessment|summary)\b",title):return "summary"
    if re.search(r"\b(?:factual|narrative|statement of facts|record context|investigative|findings|analysis|evidence)\b",title):return "facts"
    if not title:return "facts"
    return None

def paragraphs(draft):
    """Extract complete markdown paragraphs/bullets; tables handled separately."""
    lines=draft.splitlines()
    skip=set(i for a,b,_,_ in model_tables(draft) for i in range(a,b))
    title="";buf=[];start=0
    def flush():
        nonlocal buf
        if not buf:return None
        value=flat(" ".join(buf));buf=[]
        value=re.sub(r"^(?:[-*•]\s+|\d+[.)]\s+)","",value)
        return title,value,start+1
    for idx,line in enumerate(lines):
        if idx in skip:
            record=flush()
            if record:yield record
            continue
        line=line.strip()
        heading=re.match(r"^#{1,6}\s+(.+)$",line)
        bold_heading=re.fullmatch(r"\*\*([^*]{1,110})\*\*\s*:?",line)
        if heading or bold_heading:
            record=flush()
            if record:yield record
            title=(heading or bold_heading)[1];continue
        if not line or line=="END OF LEXAUDIT REPORT":
            record=flush()
            if record:yield record
            continue
        if re.match(r"^(?:[-*•]\s+|\d+[.)]\s+)",line):
            record=flush()
            if record:yield record
        if not buf:start=idx
        buf.append(line)
    record=flush()
    if record:yield record

def rank(row):
    body=row["text"]
    sources=len({r["source_id"] for r in row["refs"]})
    facts=bool(re.search(r"\$\s*[\d,]+|\b20\d{2}[-/]\d|\b\d{2,}\b",body))
    return (row.get("origin")!="reconciliation row",sources>1,facts,min(len(row["refs"]),5),min(len(body),800))

def diverse(rows,limit,already=None):
    """At most one entry per batch per round; retain differing assertions."""
    already=already if already is not None else set()
    by=defaultdict(list)
    for row in sorted(rows,key=rank,reverse=True):by[row["batch"]].append(row)
    selected=[]
    while by and len(selected)<limit:
        for b in list(by):
            q=by[b]
            while q:
                row=q.pop(0)
                k=(flat(row["text"]).casefold(),tuple(sorted((r["source_id"],r["locator"]) for r in row["refs"])))
                if k in already:continue
                already.add(k);selected.append(row);break
            if not q:del by[b]
            if len(selected)>=limit:break
    return selected

def request_rows(ledger):
    review=ledger.get("request_item_review") or {}
    original=[x for x in review.get("items",[]) if x.get("item_role_hint")=="request item candidate"]
    # Balance the preview across request documents rather than showing only the first file.
    by=defaultdict(list)
    for item in original:by[item["source_id"]].append(item)
    out=[]
    while by:
        for sid in list(by):
            out.append(by[sid].pop(0))
            if not by[sid]:del by[sid]
    return out

def source_heading(header):
    if table_kind(header)=="source_inventory":return True
    low=[flat(h).casefold() for h in header]
    return table_kind(header)!="reconciliation" and bool(re.search(r"\b(?:source|document|record|file)\b",low[0])) and any(re.search(r"\b(?:classification|contents|summary|relevance|description)\b",x) for x in low[1:])

def original_request_matrix(ledger,mapped_rows):
    """Only saved exact original-item links are used; no guessed semantic mapping."""
    from batch_comparison import label_kind
    def label(status):
        st=flat(status).strip("* ")
        if label_kind(st)=="no_match_reported":return "Not identified in this batch"
        if st.casefold()=="fully produced":return "Record identified; completeness unverified"
        if label_kind(st)=="reference_only":return "Reference only (batch label)"
        if label_kind(st)=="candidate_reported":return "Possible responsive evidence (batch label)"
        return st or "Review required"
    matrix=[]
    for r in request_rows(ledger):
        linked=[]
        for candidate in r.get("model_row_candidates",[]):
            key=(candidate.get("draft_scope"),candidate.get("row_number"))
            row=mapped_rows.get(key)
            if row is not None:linked.append(dict(row,draft_scope=key[0],row_number=key[1],qualified_label=label(row.get("status",""))))
        refs=[]
        for row in linked:
            for ref in row["refs"]:
                if ref not in refs:refs.append(ref)
        # No aggregate production/completeness finding. Positive evidence may
        # exist in unlinked batches, even when all linked rows say not identified.
        kinds={label_kind(x["status"]) for x in linked}
        if any(label_kind(x["status"])=="candidate_reported" and x["refs"] for x in linked):
            outcome="Model-reported candidate evidence in a linked batch — verify"
        elif any(label_kind(x["status"])=="reference_only" and x["refs"] for x in linked):
            outcome="Related reference in a linked batch — verify substantive response"
        elif linked and kinds=={"no_match_reported"}:
            outcome="No positive match in linked batch rows; overall status unknown"
        elif linked:
            outcome="Linked batch row(s) require verification; overall status unknown"
        else:
            outcome="Unmapped — original request source available; review required"
        if len(kinds)>1:outcome+="; batch labels differ"
        matrix.append(dict(r,linked_rows=linked,checked_production_locators=refs,review_outcome=outcome))
    return matrix

def build(ledger,*,include_gap_inventory=False):
    manifest=ledger.get("manifest",{})
    rows=defaultdict(list);tally=Counter();inventory=[];gaps=defaultdict(list);mapped_rows={}
    batches=ledger.get("batches",[])
    for number,b in enumerate(batches,1):
        if b.get("status")!="reported" or not isinstance(b.get("report"),str):continue
        draft=b["report"];ctx=context(b,manifest)
        for heading,value,line in paragraphs(draft):
            kind=category(heading,value)
            if kind is None or len(value)<30:continue
            if len(value)>1800:tally["long_text_omitted"]+=1;continue
            refs=verified(value,ctx,tally)
            if not refs:continue
            # A batch-local absence statement cannot be the report's factual conclusion.
            if kind in ("summary","facts","analysis") and re.search(r"(?i)\b(?:no responsive|not produced|not located|not identified|fully produced|all responsive|no evidence)\b",value):
                kind="gap"
            rows[kind].append({"batch":number,"text":value,"refs":refs,"line":line,"heading":heading})
        row_number=0
        for _,_,header,table in model_tables(draft):
            if table_kind(header)=="reconciliation":
                from batch_comparison import cell as get,label_kind
                for raw,cells in table:
                    row_number+=1
                    refs=verified(raw,ctx,tally)
                    status=get(header,cells,("status",))
                    mapped_rows[(f"Batch {number}",row_number)]={"refs":refs,"status":status}
                    if not refs:continue
                    requested=get(header,cells,("requested records","requested record","request scope"))
                    responsive=get(header,cells,("responsive record","responsive document"))
                    gap=get(header,cells,("deficienc","gap"))
                    question=get(header,cells,("uncertaint","review requirement"))
                    if label_kind(status) not in ("candidate_reported","reference_only") or not (responsive or gap):continue
                    label="Record identified; completeness unverified" if status.casefold().strip("* ")=="fully produced" else status
                    value="; ".join(x for x in ("Requested wording in batch row: "+requested,"Batch model status: "+label,
                      "Potential responsive records: "+responsive if responsive else "",
                      "Batch-described gap: "+gap if gap else "",
                      "Review question: "+question if question else "") if x)
                    if len(value)>1500:tally["long_row_omitted"]+=1;continue
                    # Row wording is a model assertion, not independently anchored
                    # to a request unless the separate request audit established it.
                    rows["facts"].append({"batch":number,"text":value+". "+cite(refs),"refs":refs,"origin":"reconciliation row"})
                continue
            if not source_heading(header):continue
            for raw,cells in table:
                value="; ".join(f"{h}: {v}" for h,v in zip(header,cells))
                if len(value)>1800:tally["long_inventory_omitted"]+=1;continue
                refs=verified(raw,ctx,tally)
                if refs:inventory.append({"batch":number,"text":value,"refs":refs})
        for g in production_gaps(draft,limited=True).get("groups",[]):
            for item in g["items"]:
                if not item.get("gap") and not item.get("question"):continue
                # Cite the original supporting fields, not a guessed request/production relationship.
                refs=verified(item.get("citations",""),ctx,tally)
                if not refs:continue
                text=" — ".join(v for v in (item.get("requested"),item.get("gap"),item.get("question")) if v)
                if len(text)>1800:tally["long_gap_omitted"]+=1;continue
                if g["level"]=="missing":
                    # Do not convert no match in one batch into a production gap.
                    title="Batch-local non-identification — other batches may contain responsive evidence"
                else:title={"reference":"Potential reference-only response reported by a batch",
                            "incomplete":"Potential incomplete record reported by a batch",
                            "partial_answer":"Potential partial answer reported by a batch",
                            "partial":"Potential partial production reported by a batch",
                            "review":"Other source-linked verification questions"}.get(g["level"],"Source-linked follow-up")
                gaps[(g["level"],title)].append({"batch":number,"text":text,"refs":refs,"item":item})
    already=set()
    primary=diverse(rows["summary"]+rows["analysis"]+rows["facts"],5,already)
    details=diverse(rows["analysis"]+rows["facts"]+rows["summary"],10,already)
    follow=diverse(rows["followup"]+rows["gap"],5,already)
    selected_inventory=diverse(inventory,12)
    gap_groups=[]
    gap_seen=set()
    for (level,title),candidates in sorted(gaps.items(),key=lambda v:{"incomplete":0,"reference":1,"partial_answer":2,"partial":3,"review":4,"missing":5}.get(v[0][0],6)):
        chosen=diverse(candidates,2,gap_seen)
        items=[]
        for r in chosen:
            item=dict(r["item"]);item["item"]=f"Batch {r['batch']} · {item['item']}"
            item["citations"]=cite(r["refs"])
            item["qualification"]="Batch-local model wording; may be contradicted or supplemented elsewhere. No overall request mapping established."
            items.append(item)
        if items:gap_groups.append({"level":level,"title":title,"items":items})
    gap_review={"scope":"Selected source-linked batch follow-up leads, not counts of unique missing records. Every batch may have considered overlapping requests. No global absence or completeness finding.",
                "groups":gap_groups,"limited":True,"batch_local":True,"unparsed":False}
    requested=original_request_matrix(ledger,mapped_rows)
    display=["## 1. Executive assessment",SCOPE]
    if primary:
        for r in primary:display.append(f"- **Batch {r['batch']} draft — review:** {r['text']}")
    else:display.append("No complete narrative excerpt with resolved production citations was recovered from the batch drafts. Use the available source summaries, original drafts and local leads below; do not infer a lack of substantive evidence.")
    display.extend(["## 2. Substantive factual and discrepancy review","Additional selected batch statements; compare potentially conflicting observations against original sources."])
    for r in details:display.append(f"- **Batch {r['batch']} draft — review:** {r['text']}")
    if not details:display.append("No additional distinct, fully source-located narrative excerpt selected. Original batch drafts are retained.")
    display.extend(["## 3. Document inventory and substantive source summaries","Selected original model inventory entries with verified production locations; a summary is not an authenticated finding."])
    if selected_inventory:
        display.extend(["| Batch | Source summary (original model wording) | Production citations |","|---|---|---|"])
        for r in selected_inventory:
            display.append(f"| {r['batch']} | {cell(r['text'])} | {cite(r['refs'][:8])} |")
    else:display.append("No source inventory rows with resolved production locators extracted; full batch drafts and source register remain available.")
    display.extend(["## 4. Request-by-request source review","Independent request item inventory, not semantic cross-batch reconciliation. Candidate locators are lexical/identifier leads only; no match or unmapped row is not proof of nonproduction."])
    if requested:
        display.extend(["| Original item | Requested wording (excerpt) | Review status | Request source and possible production leads |","|---|---|---|---|"])
        for r in requested[:18]:
            links=[{"source_id":r["source_id"],"locator":r["locator"]}]
            possible=r.get("candidate_locations",[])[:2]
            exact_refs=r["checked_production_locators"]
            status=r["review_outcome"]
            labels="; ".join(row["draft_scope"]+": "+row["qualified_label"] for row in r["linked_rows"][:3])
            if labels:status+=". "+labels
            display.append(f"| {cell(r['marker'])} | {cell(trim(r.get('text'),300))} | {cell(status)} | {cite(links)}"+("; Linked batch locators: "+cite(exact_refs[:4]) if exact_refs else "")+ ("; Possible leads: "+cite(possible) if possible else "")+" |")
        display.append(f"Showing {min(18,len(requested))} of {len(requested)} numbered request candidates; all original item wording, mappings and retrieval candidates are in the workbook. Unnumbered request components may also be relevant.")
    else:display.append("No numbered items recognized; inspect the original requests and full model reconciliation rows.")
    display.extend(["## 5. Recommended follow-up","These are selected batch-local review questions. Do not infer the requested record is absent across the production."])
    for r in follow:display.append(f"- **Batch {r['batch']} draft — review:** {r['text']}")
    if not follow:display.append("No additional source-linked follow-up paragraph extracted. Review batch gap table and original drafts.")
    comparison=ledger.get("batch_comparison_review") or {}
    if comparison:display.append(f"The exact-wording diagnostic groups {len(comparison.get('groups',[]))} paraphrased or repeated row labels from {comparison.get('model_rows',0)} raw batch rows. These are not distinct requested items. The full comparison and source records remain in the evidence workbook.")
    display.append("Every original batch draft, including omitted or unresolved statements, remains in the JSON ledger and workbook. This presentation adds no AI analysis.")
    result={"draft":"\n".join(display),"gap_review":gap_review,"diagnostics":{"eligible_narrative":{k:len(v) for k,v in rows.items()},"eligible_inventory":len(inventory),"eligible_gap_rows":sum(map(len,gaps.values())),"selected_narrative":len(primary)+len(details)+len(follow),"selected_inventory":len(selected_inventory),"selected_gap_rows":sum(len(g["items"]) for g in gap_groups),**dict(tally)},"scope":SCOPE}
    if include_gap_inventory:
        result["request_matrix"]=requested
        result["gap_inventory"]=[dict(r["item"],batch=r["batch"],level=level,category=title,verified_production_locators=r["refs"]) for (level,title),candidates in gaps.items() for r in candidates]
    return result

def applicable(ledger):
    return bool(ledger.get("batch_only_review") and not ledger.get("global_report_candidate") and not (ledger.get("limited_cross_group_draft") or {}).get("report") and any(b.get("report") for b in ledger.get("batches",[])))
