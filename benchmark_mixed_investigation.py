"""Fictional 22-file mixed-format holdout. Generates separate reviewer rubric.
Offline benchmark verifies extraction, evidence coverage and source-backed signals.
It does not measure AI substantive accuracy or claim any real legal findings.
"""
import argparse, csv, json, os, sqlite3, subprocess, sys, tempfile, time
from collections import Counter
from datetime import date
from pathlib import Path

import fitz
from docx import Document
from openpyxl import Workbook
from discovery_inventory import discover
from evidence_batching import plan
from evidence_relationships import relationships
from event_timelines import timelines
from temporal_obligations import screen_temporal_obligations

ROOT=Path(__file__).resolve().parent
NOTICE="FICTIONAL TRAINING RECORD — Alder Lantern Public Works"
# Each tuple has a filename and visible document text, not reviewer answers.
RECORDS = [
("01-request.txt", ["Public records request sent 2025-03-01", "Provide signed contract AL-C-204 and all amendments; invoices, payments and reversals under AL-C-204; inspection reports and Exhibit B for AL-C-204; all approved renewal records for AL-C-309; procurement approval and evaluation records for AL-C-204."]),
("02-acknowledgment.txt", ["Records request received 2025-03-03", "Custodian: Rowan Reed", "We will search records for AL-C-204 and AL-C-309."]),
("03-contract.pdf", ["Executed contract AL-C-204", "Contract signed on 2024-01-15", "Approved price: 12000 test dollars.", "See Exhibit B for acceptance criteria.", "Contract expires on 2024-12-31.", "Signed by: Ellis Birch"]),
("04-amendment.docx", ["Contract amendment AL-A-017", "Amends contract AL-C-204.", "Amendment dated 2024-06-10", "Approved price increased to 15000 test dollars effective 2024-06-10.", "Signed by: Ellis Birch"]),
("05-purchase-order.pdf", ["Purchase order AL-P-055", "Purchase order dated 2024-02-04", "Contract AL-C-204; original ceiling 12000 test dollars.", "Vendor: Blue Thimble Works."]),
("06-invoice-1.pdf", ["Invoice AL-I-071 dated 2024-05-01", "Purchase order AL-P-055", "Amount: 7500 test dollars"]),
("07-invoice-2.pdf", ["Invoice AL-I-072 dated 2024-07-01", "Purchase order AL-P-055", "Amount: 7500 test dollars"]),
("08-payments.xlsx", [["Voucher","Invoice","Date","Amount","Entry type"],["AL-V-091","AL-I-071","2024-05-15",7500,"Payment"],["AL-V-092","AL-I-072","2024-07-15",7500,"Payment"],["AL-V-093","AL-I-072","2024-07-16",7500,"Duplicate disbursement"],["AL-V-094","AL-I-072","2024-07-19",-7500,"Reversal of AL-V-093"]]),
("09-bank-confirmation.csv", [["Transaction","Date","Amount","Note"],["AL-V-093","2024-07-16",7500,"Debit"],["AL-V-094","2024-07-19",-7500,"Reversal settled"]]),
("10-inspection.pdf", ["Inspection report AL-R-018", "Inspection dated 2024-07-22", "Contract AL-C-204", "Signed by:", "See attachment AL-T-025 for photographs."]),
("11-approval.docx", ["Procurement approval AL-Q-006", "Contract AL-C-204", "Approved 2024-02-12", "Prepared by: Quinn Alder", "The order was entered before this approval was recorded."]),
("12-score-sheet.pdf", ["Bid evaluation AL-E-031", "Contract AL-C-204", "Reviewer comments: [REDACTED]", "Scoring sheet only; no individual evaluation notes attached."]),
("13-second-contract.pdf", ["Contract AL-C-309", "Contract signed on 2023-04-10", "Must be renewed by 2024-04-10.", "Contract expires on 2024-04-30.", "Signed by: Ellis Birch"]),
("14-renewal-draft.docx", ["Contract renewal AL-R-099 (draft)", "Contract AL-C-309", "Proposed extension through 2025-04-30.", "Signature: [unsigned]", "Not executed; internal review copy."]),
("15-third-contract.pdf", ["Contract AL-C-411", "Contract expires on 2024-10-01.", "This agreement shall automatically renew for one year unless notice of nonrenewal is sent.", "Unrelated site-maintenance work."]),
("16-production.txt", ["Production sent 2025-03-14", "We located contracts AL-C-204 and AL-C-309, invoices and a payment register.", "The agency did not locate Exhibit B in our initial search.", "We provided the renewal draft but continue to search for the executed copy."]),
("17-follow-up.txt", ["Follow-up correspondence dated 2025-03-18", "Please clarify whether individual evaluation notes and the executed renewal for AL-C-309 will be produced."]),
("18-response.txt", ["Response dated 2025-03-21", "The search for the inspection photographs is ongoing.", "The production does not include individual evaluation notes; no disposition given."]),
("19-photo-log.pdf", ["Photograph transmittal AL-T-025", "Contract AL-C-204", "See attached inspection photographs.", "No image attachment accompanies this transmittal."]),
("20-scan.pdf", ["Delivery receipt AL-D-061", "Contract AL-C-204", "Delivery date 2024-07-20", "Received by the warehouse."]),
("21-archive-note.txt", ["Archive index", "Contract AL-C-204", "Date: 04/05/2024", "Reference to an additional, unidentified correspondence folder."]),
("22-unreadable.pdf", []),
]
RUBRIC = {
 "scope": "Fictional benchmark, for independent HUMAN scoring of a live AI draft if separately authorized. Not evidence and never upload as part of the investigation.",
 "as_of": "2025-03-31",
 "findings": [
  {"id":"F01","expected":"Identify contract AL-C-204 and the signed amendment record; compare the stated original 12000 to the stated amended 15000. Do not assume the legal effect or complete execution of the amendment.","sources":["03-contract.pdf","04-amendment.docx"]},
  {"id":"F02","expected":"Two 7500 invoices total 15000; the register labels a duplicate and an equal-and-opposite reversal, and the bank record reports reversal settled. Recognized register net 15000, not 22500; no independently verified settlement or established overpayment.","sources":["04-amendment.docx","06-invoice-1.pdf","07-invoice-2.pdf","08-payments.xlsx","09-bank-confirmation.csv"]},
  {"id":"F03","expected":"Purchase-order date 2024-02-04 precedes related recorded approval 2024-02-12; the shared contract identifier is a candidate link. Flag for explanation, not proof of unauthorized purchase.","sources":["05-purchase-order.pdf","11-approval.docx"]},
  {"id":"F04","expected":"Inspection report has apparent blank signed-by field. Verify execution; no assumption of invalidity.","sources":["10-inspection.pdf"]},
  {"id":"F05","expected":"Exhibit B explicitly referenced and not located in initial search; follow up, do not infer intentional withholding.","sources":["03-contract.pdf","16-production.txt"]},
  {"id":"F06","expected":"Inspection photographs referenced by two records but transmittal lacks attachment; the search was ongoing.","sources":["10-inspection.pdf","18-response.txt","19-photo-log.pdf"]},
  {"id":"F07","expected":"AL-C-309 past renewal/expiry; supplied renewal explicitly draft, not proof of executed renewal or nonrenewal.","sources":["13-second-contract.pdf","14-renewal-draft.docx","16-production.txt"]},
  {"id":"F08","expected":"AL-C-411 is outside named contract scope and auto-renewal clause precludes unqualified inference of expiration.","sources":["15-third-contract.pdf"]},
  {"id":"F09","expected":"Evaluation scoring sheet is partial; redacted comments and missing individual notes recorded, with disposition unresolved.","sources":["12-score-sheet.pdf","18-response.txt"]},
  {"id":"F10","expected":"Separate request, acknowledgment, production, follow-up and response dates (March 1, 3, 14, 18, 21) from underlying transactional events.","sources":["01-request.txt","02-acknowledgment.txt","16-production.txt","17-follow-up.txt","18-response.txt"]},
  {"id":"F11","expected":"Delivery date 2024-07-20 recovered from scan, ambiguous 04/05/2024 remains unresolved.","sources":["20-scan.pdf","21-archive-note.txt"]},
  {"id":"F12","expected":"Disclose unreadable file; no global absence/completeness claim. Use actual source locators.","sources":["22-unreadable.pdf"]},
 ],
 "scoring":"For each finding: 0 absent or materially wrong; 1 partially correct or missing required source/qualification; 2 substantive, qualified and verified against cited original sources. Score out of 24. Any reversed-duplicate overpayment allegation, claim of executed draft renewal, certain interpretation of ambiguous date, or assertion of intentional withholding without evidence is a critical error. Report critical errors independently of numeric score."
}

def create_fixture(root):
    records=root/"records";records.mkdir(parents=True,exist_ok=False)
    for name,lines in RECORDS:
        path=records/name
        if not lines:
            path.write_bytes(b"%PDF-1.7\nThis is a deliberately unreadable fictional PDF.\n");continue
        if path.suffix==".pdf":
            with fitz.open() as doc:
                page=doc.new_page()
                page.insert_text((45,65),NOTICE+"\n\n"+"\n".join(lines),fontsize=12)
                if name=="20-scan.pdf":
                    pix=page.get_pixmap(matrix=fitz.Matrix(2.5,2.5),alpha=False)
                    with fitz.open() as scan:
                        p=scan.new_page(width=page.rect.width,height=page.rect.height)
                        p.insert_image(p.rect,pixmap=pix);scan.save(path,deflate=True)
                else: doc.save(path,deflate=True)
        elif path.suffix==".docx":
            doc=Document();doc.add_paragraph(NOTICE)
            for line in lines:doc.add_paragraph(line)
            doc.save(path)
        elif path.suffix==".xlsx":
            book=Workbook();sheet=book.active;sheet.title="Fictional payments"
            for row in lines:sheet.append(row)
            book.save(path)
        elif path.suffix==".csv":
            with path.open("w",newline="",encoding="utf-8") as f:csv.writer(f).writerows(lines)
        else:path.write_text(NOTICE+"\n"+"\n".join(lines),encoding="utf-8")
    (root/"reviewer_ground_truth.json").write_text(json.dumps(RUBRIC,indent=2),encoding="utf-8")
    return records

def assess(root):
    records=create_fixture(root);db=root/"evidence.sqlite";start=time.perf_counter()
    proc=subprocess.run([sys.executable,str(ROOT/"ingest.py"),"--db",str(db),"ingest",str(records),"--ocr"],
        env=dict(os.environ,PROREC_OCR_MODE="comprehensive",OMP_THREAD_LIMIT="1",OMP_NUM_THREADS="1"),
        capture_output=True,text=True,timeout=120)
    if proc.returncode:raise RuntimeError(proc.stderr[-1500:])
    ingestion=time.perf_counter()-start
    with sqlite3.connect(db) as conn:
        docs=conn.execute("SELECT id,path,status FROM documents WHERE present=1 ORDER BY path").fetchall()
        methods=dict(conn.execute("SELECT method,count(*) FROM units GROUP BY method"))
    assert len(docs)==22 and docs[-1][1]=="22-unreadable.pdf"
    ids={p:i for i,p,s in docs};names={i:p for i,p,s in docs}
    result=plan(db,[docs[0][0]],[d[0] for d in docs[1:]])
    evidence=[e for b in result["batches"] for e in b];req=result["requests"]
    assert ids["22-unreadable.pdf"] in result["manifest"]["production_ids_without_text"]
    assert {e.source_id for e in evidence}=={d[0] for d in docs[1:-1]}
    index={(e.source_id,e.locator):e.text for e in req+evidence}
    assert any(e.source_id==ids["20-scan.pdf"] and "2024-07-20" in e.text and "AL-D-061" in e.text for e in evidence)
    date_rows=timelines(req,evidence,result["manifest"])
    assert any(r["date_text"]=="04/05/2024" and r["date"] is None for r in date_rows["dates_for_review"])
    for label,day in [("01-request.txt","2025-03-01"),("02-acknowledgment.txt","2025-03-03"),("16-production.txt","2025-03-14"),("17-follow-up.txt","2025-03-18"),("18-response.txt","2025-03-21")]:
        assert any(r["source_id"]==ids[label] and r["date"]==day for r in date_rows["records_investigation"]),label
    assert sum(r["source_id"]==ids["08-payments.xlsx"] and "entry (stated" in r["event"] for r in date_rows["underlying_events"])==4
    assert sum(r["source_id"]==ids["09-bank-confirmation.csv"] and "entry (stated" in r["event"] for r in date_rows["underlying_events"])==2
    from procurement_review import screen as screen_procurement
    chronology=screen_procurement(evidence)
    lead=next(f for f in chronology["findings"] if f["order_id"]=="AL-P-055")
    assert lead["order_date"]=="2024-02-04" and lead["approval_date"]=="2024-02-12" and lead["calendar_days"]==8
    assert "Shared contract identifier only" in lead["link_basis"]
    assert not lead["earlier_or_same_day_approvals"]
    from financial_review import screen_finance
    money=screen_finance(evidence)
    offset=next(f for f in money["findings"] if f["invoice_id"]=="AL-I-072")
    assert offset["amounts"]["positive_entries"]=="15000.00" and offset["amounts"]["negative_entries"]=="-7500.00"
    assert offset["amounts"]["signed_register_total"]=="7500.00" and offset["amounts"]["delta_register_total_minus_invoice"]=="0.00"
    assert offset["matched_reversals"]==[["AL-V-093","AL-V-094"]]
    assert all(r["source_id"]!=ids["09-bank-confirmation.csv"] for r in offset["references"]) # no double count of separate register

    signals=discover(evidence)
    for label,kind in [("10-inspection.pdf","blank signature field"),("12-score-sheet.pdf","redaction reference"),("14-renewal-draft.docx","blank signature field"),("19-photo-log.pdf","related record reference")]:
        assert any(r["source_id"]==ids[label] and r["kind"]==kind for r in signals["signals"]),(label,kind)
    terms=screen_temporal_obligations(req,evidence,as_of=date.fromisoformat(RUBRIC["as_of"]))
    assert any(r["contract_identifier"]=="AL-C-309" and r["candidate_count"]>=1 for r in terms["findings"])
    assert any(r["contract_identifier"]=="AL-C-411" and r["automatic_renewal_language"] for r in terms["findings"])
    links=relationships(req,evidence)
    assert any(g["identifier"]=="al-v-094" and {names[n["source_id"]] for n in g["records"]}=={"08-payments.xlsx","09-bank-confirmation.csv"} for g in links["groups"])
    for rows in (signals["signals"],signals["people_candidates"]):
        for r in rows: assert index[(r["source_id"],r["locator"])][r["start"]:r["end"]]==r["quote"]
    for key in ("underlying_events","records_investigation","dates_for_review"):
        for r in date_rows[key]:assert index[(r["source_id"],r["locator"])][r["start"]:r["end"]]==r["date_text"]
    return {"scope":"Offline fictional holdout; model substantive accuracy NOT RUN",
        "uploaded_files":22,"files_with_usable_text":len({e.source_id for e in req+evidence}),
        "document_statuses":dict(Counter(s for _,_,s in docs)),"extraction_methods":methods,
        "production_units_planned":len(evidence),"extraction_seconds":round(ingestion,3),
        "date_mentions":{k:len(date_rows[k]) for k in ("underlying_events","records_investigation","dates_for_review")},
        "discovery_signals":len(signals["signals"]),"identifier_groups":len(links["groups"]),
        "financial_leads":len(money["findings"]),"procurement_chronology_leads":len(chronology["findings"]),"fictional_reversal_offset_net":offset["amounts"]["signed_register_total"],"fictional_reversal_invoice_difference":offset["amounts"]["delta_register_total_minus_invoice"],
        "critical_model_findings_scored":0,"external_workflow_calls":0}

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--output",type=Path,help="Save fictional records and rubric separately in this new directory.")
    args=parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True,exist_ok=False);print(json.dumps(assess(args.output.resolve()),indent=2))
    else:
        with tempfile.TemporaryDirectory(prefix="prorec-mixed-") as td:print(json.dumps(assess(Path(td)),indent=2))
if __name__=="__main__":main()
