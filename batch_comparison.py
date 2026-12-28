"""Cross-batch comparison of exact model request-row labels and source locators.

No semantic reconciliation, no global absence/fulfillment certification. Exact
wording is grouped only when unambiguous; original batch drafts remain intact.
"""
import re
from collections import defaultdict
from dify_backend import Evidence
from report_focus import model_tables,table_kind
from source_verification import verify_report_references,reference_candidates

SCOPE=("Local comparison of model rows with exactly matching request item and wording. "
       "A cited production locator is a source to verify, not proof of responsiveness. "
       "A batch with no reported match may contain relevant records; items not matched across batches were not conclusively reconciled. No global absence, fulfillment, or legal determination.")

def clean(s):return " ".join(str(s or "").replace("**","").replace("`","").split())
def cell(header,row,needles):
    for h,v in zip(header,row):
        if any(n in clean(h).casefold() for n in needles):return clean(v)
    return ""
def key(label,request):return clean(label).casefold(),clean(request).casefold()

def label_kind(status):
    s=clean(status).casefold()
    if re.search(r"\b(?:not produced|not identified|no responsive|no match|missing)\b",s):return "no_match_reported"
    if re.search(r"\b(?:reference only|related reference|context only)\b",s):return "reference_only"
    if re.search(r"\b(?:partially produced|fully produced|record identified|partial answer|incomplete record|responsive record)\b",s):return "candidate_reported"
    return "review"

def compare(ledger):
    names={d["id"]:d["path"] for d in ledger.get("manifest",{}).get("documents",[])}
    req=[Evidence(r["source_id"],r["locator"],"") for r in ledger.get("manifest",{}).get("request_sources",[])]
    batches=ledger.get("batches",[]);reported=[n for n,b in enumerate(batches,1) if b.get("status")=="reported"]
    grouped=defaultdict(list);raw=0;unclassified=0
    for n,b in enumerate(batches,1):
        if b.get("status")!="reported" or not b.get("report"):continue
        prod=[Evidence(r["source_id"],r["locator"],"") for r in b["sources"]];prod_ids={e.source_id for e in prod}
        for _,_,header,rows in model_tables(b["report"]):
            if table_kind(header)!="reconciliation":continue
            for _,cells in rows:
                raw+=1;label=clean(cells[0]);requested=cell(header,cells,("requested records","requested record","request scope"))
                status=cell(header,cells,("status",));citations=cell(header,cells,("supporting evidence","source citation","citation"))
                responsive=cell(header,cells,("responsive record","responsive document"))
                if not label or not requested or not status:unclassified+=1;continue
                combined="; ".join(x for x in (responsive,citations) if x)
                checks=verify_report_references(combined,req+prod,names)
                # Count only exact locators from THIS batch's production, not request citations.
                refs=[]
                for candidate in reference_candidates(combined,names):
                    if candidate["source_id"] not in prod_ids:continue
                    for loc in candidate["locators"]:
                        if not any(e.source_id==candidate["source_id"] and (e.locator==loc or e.locator.startswith(loc+"/part:")) for e in prod):continue
                        pair={"source_id":candidate["source_id"],"locator":loc}
                        if pair not in refs:refs.append(pair)
                grouped[key(label,requested)].append({"batch":n,"item":label,"requested":requested,
                    "model_status":status,"kind":label_kind(status),"production_locators":refs,
                    "responsive_text":responsive,"citations":citations,"citation_review":checks["status"]})
    groups=[]
    for rows in grouped.values():
        counts=defaultdict(int)
        for r in rows:counts[r["batch"]]+=1
        ambiguous=any(v>1 for v in counts.values())
        matched=[r for r in rows if r["kind"]=="candidate_reported" and r["production_locators"]]
        unverified=[r for r in rows if r["kind"]=="candidate_reported" and not r["production_locators"]]
        references=[r for r in rows if r["kind"]=="reference_only"]
        not_found=[r for r in rows if r["kind"]=="no_match_reported"]
        row_batches=sorted(counts)
        if ambiguous:outcome="Duplicate matching rows in a batch — review"
        elif matched:outcome="Model-reported potential matches with production locators — verify"
        elif unverified:outcome="Model-reported possible matches without verified production locator"
        elif references:outcome="Reference-only model rows — verify substantive response"
        elif row_batches==reported and len(reported)==len(batches) and len(not_found)==len(rows):outcome="No positive match reported for this exact item in batch rows — verify scope and originals"
        else:outcome="Unresolved; item wording or batch-row coverage incomplete"
        groups.append({"item":rows[0]["item"],"requested":rows[0]["requested"],"outcome":outcome,
                       "row_batches":row_batches,"reported_batches":reported,"candidate_batches":sorted({r["batch"] for r in matched}),
                       "duplicate_rows":ambiguous,"rows":rows})
    groups.sort(key=lambda x:(not bool(x["candidate_batches"]),x["item"],x["requested"]))
    return {"scope":SCOPE,"model_rows":raw,"unclassified_rows":unclassified,"groups":groups,
            "planned_batches":len(batches),"reported_batches":reported}

def summary_text(review,limit=30):
    """Short principal comparison; complete original drafts remain workbook/ledger."""
    def esc(s):return str(s).replace("|","¦").replace("\n"," ")
    groups=review["groups"]
    lines=["## Cross-batch request comparison",review["scope"],
           f"{len(groups)} exact item/wording groups from {review['model_rows']} model rows; {review['unclassified_rows']} rows could not be matched to an item/status.",
           "| Request item | Requested records | Reported batch coverage | Review lead | Candidate production citations |",
           "|---|---|---|---|---|"]
    for g in groups[:limit]:
        citations=[]
        for r in g["rows"]:
            if r["kind"]!="candidate_reported":continue
            for c in r["production_locators"]:
                tag=f"[Source: {c['source_id']} | Locator: {c['locator']}]"
                if tag not in citations:citations.append(tag)
        fields=[g["item"],g["requested"],f"{len(g['row_batches'])} of {len(g['reported_batches'])} reported batches; candidate rows {len(g['candidate_batches'])}",g["outcome"],"; ".join(citations[:5])]
        lines.append("| "+" | ".join(esc(x) if i!=4 else str(x) for i,x in enumerate(fields))+" |")
    if len(groups)>limit:lines.append(f"{len(groups)-limit} additional item groups in the Cross-batch comparison workbook sheet.")
    lines.append("Original batch-specific findings, source summaries, reconciliation rows and all details remain in the evidence workbook/JSON ledger. This table is not a synthesized investigative conclusion.")
    return "\n".join(lines)
