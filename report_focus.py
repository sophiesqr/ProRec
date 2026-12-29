"""Render a manageable review draft without deleting the complete analysis.

Importance comes first from the model's findings, request reconciliation and citations;
presentation selection is a deterministic fallback (not independent semantic relevance).
"""
import re
from collections import Counter
from ai_report_render import split_row,is_separator

def model_tables(text):
    lines=(text or "").splitlines();i=0
    while i<len(lines):
        header=split_row(lines[i])
        if header and i+1<len(lines) and is_separator(split_row(lines[i+1])):
            j=i+2;rows=[]
            while j<len(lines):
                row=split_row(lines[j])
                if not row or len(row)!=len(header):break
                rows.append((lines[j],row));j+=1
            yield i,j,header,rows
            i=j
        else:i+=1

def table_kind(header):
    low=[x.casefold().replace("*","") for x in header]
    if (any("request" in h and ("identifier" in h or "item" in h) for h in low) or (low[0].strip() in ("item","request") and any("requested" in h for h in low))) and any("status" in h for h in low):return "reconciliation"
    if ("source" in low[0] or re.fullmatch(r"(?:document(?: or record| id| name| identifier)?|record(?: id| or document| name| identifier)?|file(?: name)?)",low[0].strip())) and any(re.search(r"\b(?:content|contents|summary|relevance|classification|description)\b",h) for h in low[1:]):return "source_inventory"
    return "other"

def is_large(ledger,draft):
    return bool((ledger.get("manifest") or {}).get("focused_selection")) or len((ledger.get("manifest") or {}).get("documents",[]))>30 or (ledger.get("manifest") or {}).get("production_units",0)>200 or len(draft or "")>35000 or sum(len((ledger.get("event_timelines") or {}).get(k,[])) for k in ("underlying_events","records_investigation","dates_for_review"))>100

def focus_draft(draft,documents,*,max_inventory=20,max_reconciliation=30,max_chars=35000):
    """Preserve prioritized original text/rows; all excluded rows remain in ledger/download."""
    if not isinstance(draft,str):return {"draft":draft,"omitted_inventory":0,"omitted_reconciliation":0,"omitted_other_rows":0,"omitted_paragraphs":0}
    lines=draft.splitlines();tables=list(model_tables(draft))
    inv_ranges=[(a,b) for a,b,h,_ in tables if table_kind(h)=="source_inventory"]
    narrative="\n".join(v for i,v in enumerate(lines) if not any(a<=i<b for a,b in inv_ranges))
    names={d["id"]:d.get("path",d["id"]) for d in documents};roles={d["id"]:d.get("role","") for d in documents}
    # Count exact explicit references in the narrative and reconciliation, NOT the inventory itself.
    # This is a display heuristic; relevance depends on the model and original evidence review.
    keys=sorted(set(names)|set(names.values()),key=len,reverse=True)
    matches=Counter(re.findall(r"(?<![\w.-])(?:"+"|".join(re.escape(k) for k in keys)+r")(?![\w.-])",narrative)) if keys else Counter()
    def rank_source(row):
        raw=row[0].strip("*` ");sid=raw if raw in names else next((k for k,v in names.items() if v==raw),raw)
        return (-(matches.get(sid,0)+matches.get(names.get(sid,""),0)),roles.get(sid) not in ("request","correspondence"),raw)
    def rank_request(row,status_idx):
        v=row[status_idx].casefold()
        return 0 if any(x in v for x in ("not produced","not identified","missing","reference only")) else 1 if any(x in v for x in ("partial","incomplete")) else 2 if any(x in v for x in ("unclear","review")) else 3
    omitted={"omitted_inventory":0,"omitted_reconciliation":0,"omitted_other_rows":0,"omitted_paragraphs":0}
    replacements={}
    for a,b,header,rows in tables:
        kind=table_kind(header);keep=rows
        if kind=="source_inventory" and len(rows)>max_inventory:
            keep=sorted(rows,key=lambda x:rank_source(x[1]))[:max_inventory];omitted["omitted_inventory"]+=len(rows)-len(keep)
        elif kind=="reconciliation" and len(rows)>max_reconciliation:
            idx=next(i for i,x in enumerate(header) if "status" in x.casefold())
            keep=sorted(rows,key=lambda x:rank_request(x[1],idx))[:max_reconciliation];omitted["omitted_reconciliation"]+=len(rows)-len(keep)
        elif kind=="other" and len(rows)>35:
            keep=rows[:35];omitted["omitted_other_rows"]+=len(rows)-len(keep)
        if len(keep)!=len(rows):
            replacements[a]=(b,[lines[a],lines[a+1],*[r[0] for r in keep],"",f"Showing {len(keep)} of {len(rows)} rows in this report. The complete table is retained in the detailed evidence workbook and ledger."])
    out=[];i=0
    while i<len(lines):
        if i in replacements:
            i,block=replacements[i];out.extend(block)
        else:out.append(lines[i]);i+=1
    text="\n".join(out)
    # Honor the model's ranked executive overview and preserve follow-up + all major
    # section headings. If narrative is oversized, quote only complete original
    # paragraphs/whole table blocks; explicitly disclose that this is an excerpt.
    if len(text)>max_chars:
        sections=re.split(r"(?m)(?=^#{1,2}\s+)",text)
        prioritized=sorted(range(len(sections)),key=lambda n:(0 if re.search(r"(?i)^#{1,2}.*(?:executive summary|overview|findings|follow.up|recommend)",sections[n].split("\n",1)[0]) else 1,n))
        selected={};remaining=max_chars-2000
        for n in prioritized:
            sec=sections[n]
            if len(sec)<=remaining: selected[n]=sec;remaining-=len(sec);continue
            units=[x for x in re.split(r"\n\s*\n",sec) if x]
            accepted=[]
            for unit in units:
                if len(unit)+2<=remaining:accepted.append(unit);remaining-=len(unit)+2
                else:omitted["omitted_paragraphs"]+=1
            if accepted:selected[n]="\n\n".join(accepted)
            if remaining<=0:remaining=0
        text="\n\n".join(selected[i] for i in sorted(selected))+"\n\n**This is a focused excerpt of the original model draft.** Omitted material, including any evidence or alternative explanations, remains in the detailed evidence workbook and JSON ledger."
    return {"draft":text,**omitted,
            "scope":"Focused presentation only. Materiality follows the model's cited narrative and request statuses; not a finding that unshown evidence is irrelevant. Full original drafts and tables remain available."}
