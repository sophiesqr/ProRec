"""Public fictional demonstration, built offline. Never includes user uploads or AI calls."""
from functools import lru_cache
from datetime import date
from dify_backend import Evidence

from fictional_case import RECORDS,DRAFT,ROWS,units,role

@lru_cache(maxsize=1)
def demo_ledger():
    from cross_batch import reconcile_ledger,fingerprint
    from source_verification import verify_report_references
    from report_coverage import build_coverage
    from report_consistency import review_statuses
    from production_gaps import production_gaps
    from discovery_inventory import discover
    from event_timelines import timelines
    from temporal_obligations import screen_temporal_obligations
    from evidence_relationships import relationships
    from louisiana_compliance import screen
    requests=[];production=[];documents=[]
    for sid,(name,lines) in RECORDS.items():
        record_role=role(sid)
        documents.append({"id":sid,"path":name,"status":"complete","role":record_role})
        (requests if record_role=="request" else production).extend(Evidence(sid,locator,text) for locator,text in units(sid))
    manifest={"documents":documents,"request_sources":[{"source_id":e.source_id,"locator":e.locator} for e in requests],"production_units":len(production),"planned_units":len(production),
        "production_ids_without_text":[],"unassigned_ids":[],"extraction_issues":[],"request_ids_without_text":[],"unindexed_uploads":[]}
    ledger=reconcile_ledger({"manifest":manifest,"batches":[production]},[{"batch_id":fingerprint(production),"status":"succeeded","report":DRAFT}])
    ledger.update(illustrative_preview=True,global_status="FICTIONAL ILLUSTRATIVE DRAFT - NOT LIVE AI",global_report_candidate=DRAFT)
    ledger["report_coverage"]=build_coverage(ledger)
    ledger["report_coverage"]["scope_note"]="All supplied fictional source units are represented in the offline curated ledger. No external model batch was run; locator checks do not verify substantive accuracy."
    ledger["citation_review"]=verify_report_references(DRAFT,requests+production,{d["id"]:d["path"] for d in documents})
    ledger["status_consistency_review"]=review_statuses(DRAFT)
    ledger["production_gap_review"]=production_gaps(DRAFT)
    ledger["evidence_relationships"]=relationships(requests,production)
    ledger["discovery_inventory"]=discover(production)
    ledger["event_timelines"]=timelines(requests,production,manifest)
    ledger["temporal_obligations_screen"]=screen_temporal_obligations(requests,production,as_of=date(2026,12,28))
    ledger["louisiana_statutory_screen"]=screen(requests,production)
    # Source texts here are illustrative records, not a user's uploaded documents.
    from request_item_review import numbered_request_review
    from financial_review import screen_finance
    from procurement_review import screen as procurement
    ledger["request_item_review"]=numbered_request_review(requests,DRAFT,production,{d["id"]:d["path"] for d in documents})
    ledger["request_item_review"]["scope"]=ledger["request_item_review"]["scope"].replace("Model row","Curated row").replace("model row","curated row")
    for item in ledger["request_item_review"]["items"]:
        item["model_mapping_status"]=item["model_mapping_status"].replace("model row","curated row")
    ledger["financial_review"]=screen_finance(production)
    ledger["procurement_review"]=procurement(production)
    ledger["fictional_source_records"]=[{"id":sid,"file":name,"lines":[text for _,text in units(sid)],"locators":[locator for locator,_ in units(sid)]} for sid,(name,lines) in RECORDS.items()]
    # Calculations visible in the demo are tied to explicit source statements
    # and distinct register rows, not inferred payment settlement.
    import re
    def money(text):return int(re.search(r"\$([0-9,]+)",text)[1].replace(",",""))
    original=money(RECORDS["SYN-CONTRACT"][1][2])
    revised=money(RECORDS["SYN-AMEND"][1][1].split(";")[1])
    finances={r["invoice_id"]:r["amounts"] for r in ledger["financial_review"]["findings"]}
    first,second=finances["IV-781"],finances["IV-782"]
    n=lambda row,key:int(float(row[key]))
    invoice=n(first,"labeled_invoice_amount")
    ledger["demo_metrics"]={"records":len(RECORDS),"request_items":len(ROWS),"citation_locators":ledger["citation_review"]["count"],
      "original_ceiling":original,"revised_ceiling":revised,"invoice":invoice,"remaining_variance":invoice-revised,
      "duplicate_entry":int(RECORDS["SYN-REGISTER"][1][2][2]),"positive_entries":n(first,"positive_entries"),"reversal":n(first,"negative_entries"),
      "net_register":n(first,"signed_register_total"),"second_invoice":n(second,"labeled_invoice_amount"),"second_register":n(second,"signed_register_total"),
      "second_difference":-n(second,"delta_register_total_minus_invoice")}

    from investigative_layout import organize
    ledger["structured_display_draft"]=organize("PROREC | PUBLIC RECORDS INVESTIGATION\nCurated fictional narrative; detailed evidence panels follow.\n"+DRAFT,ledger)
    return ledger

@lru_cache(maxsize=4)
def demo_export(kind):
    from ai_report_export import export
    if kind=="html":
        from portable_report import create_html
        import sqlite3
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as tmp:
            root=Path(tmp);records=root/"records";records.mkdir();dbpath=root/"demo.sqlite"
            with sqlite3.connect(dbpath) as db:
                db.executescript("CREATE TABLE documents(id TEXT,path TEXT,status TEXT,present INTEGER); CREATE TABLE units(id INTEGER,doc_id TEXT,locator TEXT,text TEXT,status TEXT,method TEXT);")
                for sid,(name,lines) in RECORDS.items():
                    if sid=="SYN-REGISTER":
                        import csv
                        with (records/name).open("w",encoding="utf-8",newline="") as stream:csv.writer(stream).writerows(lines)
                    else:(records/name).write_text("\n".join(lines),encoding="utf-8")
                    db.execute("INSERT INTO documents VALUES(?,?,?,1)",(sid,name,"complete"))
                    for locator,text in units(sid):db.execute("INSERT INTO units(doc_id,locator,text,status,method) VALUES(?,?,?,?,?)",(sid,locator,text,"ok","native"))
            return create_html(demo_ledger(),dbpath,records)
    if kind not in ("docx","pdf","md","xlsx"):raise ValueError("Unsupported fictional export")
    return export(demo_ledger(),kind)
