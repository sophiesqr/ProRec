"""Re-export a saved all-batch evidence ledger without any model or network calls.

The original file is never replaced. Locators are rechecked against each batch's
retained source manifest, not the original images or text; this is not a new
investigation, semantic verification, or authentication of the underlying records.
"""
import json,copy
from pathlib import Path
from dify_backend import Evidence
from source_verification import verify_report_references
from request_item_review import exact_item_row_links
from batch_comparison import compare,summary_text
from batch_review_report import build,applicable

def recheck(original):
    if not applicable(original):
        raise ValueError("A saved all-batch ledger with reported drafts and no consolidated AI report is required.")
    l=copy.deepcopy(original)
    m=l["manifest"];names={d["id"]:d["path"] for d in m["documents"]}
    req=[Evidence(r["source_id"],r["locator"],"") for r in m["request_sources"]]
    checks=[];before=0
    for i,b in enumerate(l["batches"],1):
        if b.get("status")!="reported":continue
        before+=int((b.get("citation_review") or {}).get("unresolved",0))
        prod=[Evidence(r["source_id"],r["locator"],"") for r in b["sources"]]
        b["citation_review"]=verify_report_references(b["report"],req+prod,names)
        checks.extend(dict(r,batch=i) for r in b["citation_review"]["references"])
    unresolved=sum(r["status"]!="LOCATOR FOUND" for r in checks)
    l["fallback_citation_review"]={"references":checks,"count":len(checks),"unresolved":unresolved,
        "status":"LOCATORS FOUND" if checks and not unresolved else "REVIEW REQUIRED",
        "limitation":"Rechecked from retained batch and request locator manifests only. Original source text and image fidelity, responsiveness and factual entailment remain unverified."}
    comparison=compare(l);l["batch_comparison_review"]=comparison;l["batch_comparison_display"]=summary_text(comparison)
    r=l.get("request_item_review") or {};items=r.get("items",[])
    old_mapped=r.get("mapped_item_candidates",0)
    if items:
        # Original numbered-item excerpts and locators are saved metadata from
        # indexing. Recheck those exact candidates; do not infer absent items.
        for item in items:
            item.pop("model_row_candidates",None);item.pop("mapping_review_reasons",None)
        stats=[exact_item_row_links(items,b["report"],names,f"Batch {i}") for i,b in enumerate(l["batches"],1) if b.get("status")=="reported"]
        mapped=sum(bool(x.get("model_row_candidates")) for x in items if x.get("item_role_hint")=="request item candidate")
        total=sum(x.get("item_role_hint")=="request item candidate" for x in items)
        for item in items:
            reasons=item.pop("mapping_review_reasons",set())
            candidate=item.get("item_role_hint")=="request item candidate"
            matched=bool(item.get("model_row_candidates"))
            if candidate and not matched and not reasons:reasons.add("No unique row cites this exact request item locator with matching item marker or wording.")
            item["mapping_review_reasons"]=sorted(reasons) if candidate else []
            item["model_mapping_status"]="Exact source + item marker/wording row candidate found; verify" if matched else "Not independently mapped to a unique model row — review required" if candidate else "Context or heading; not automatically treated as a requested record"
        r.update(mapped_item_candidates=mapped,unmapped_item_candidates=total-mapped,
                 rows_without_numbered_anchor=sum(v["rows_without_numbered_anchor"] for v in stats),
                 ambiguous_model_rows=sum(v["ambiguous_rows"] for v in stats),
                 observed_batch_rows=comparison["model_rows"],comparison_item_groups=len(comparison["groups"]),
                 requires_review=mapped<total,
                 status="POSSIBLE GROUPING OR OMITTED ITEM-LEVEL ANALYSIS — REVIEW REQUIRED" if mapped<total else "ITEM-LEVEL COMPLETENESS NOT VERIFIED")
    l["recovery_notes"]={"method":"Rechecked an existing saved ledger without new AI or original document access.",
                          "original_unresolved_locator_checks":before,"rechecked_unresolved_locator_checks":unresolved,
                          "rechecked_total_locator_checks":len(checks),"original_mapped_request_candidates":old_mapped,
                          "rechecked_mapped_request_candidates":r.get("mapped_item_candidates",0),
                          "qualification":"Exact locator existence and request-row candidate links only; factual accuracy and responsiveness are not certified. Raw model drafts and original manifest retained."}
    pack=build(l);l["batch_review_package"]=pack;l["production_gap_review"]=pack["gap_review"]
    l["focused_display_draft"]=pack["draft"];l["qualified_display_draft"]=pack["draft"]
    l["focused_report_review"]={"scope":pack["scope"],"batch_review":True}
    return l

def main():
    import argparse
    from ai_report_export import export
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger",type=Path);parser.add_argument("output",type=Path)
    args=parser.parse_args()
    if args.ledger.stat().st_size>128*1024*1024:raise ValueError("Ledger exceeds local recovery limit")
    data=recheck(json.loads(args.ledger.read_text(encoding="utf-8")))
    args.output.mkdir(parents=True,exist_ok=True)
    for kind in ("docx","pdf","xlsx"):
        with (args.output/f"ProRec_Recovered_Investigation.{kind}").open("xb") as f:f.write(export(data,kind))
    with (args.output/"ProRec_Rechecked_Evidence_Ledger.json").open("x",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False,indent=2)
    print(json.dumps(data["recovery_notes"],indent=2))

if __name__=="__main__":main()
