"""Public fictional demonstration, built offline. Never includes user uploads or AI calls."""
from functools import lru_cache
from dify_backend import Evidence

RECORDS={
"SYN-REQUEST":("01_records_request.txt",[
"Public records request sent on December 1, 2026, to the fictional Alder Bay Facilities Bureau.",
"1. Executed waterfront maintenance contract AB-240 including all signatures and exhibits.",
"2. All amendments or renewals extending AB-240 beyond November 30, 2026.",
"3. Invoice IV-781, itemized charges and supporting authorization.",
"4. Payment voucher PV-410 and evidence of settlement for IV-781.",
"5. All inspection reports and service acceptance for work under AB-240.",
"6. All correspondence concerning the invoice discrepancy and renewal of AB-240."]),
"SYN-CONTRACT":("02_maintenance_contract.txt",[
"Waterfront lighting maintenance agreement AB-240, Alder Bay Facilities Bureau and fictional vendor Lantern Field Services.",
"Effective date: June 1, 2026. The agreement expires November 30, 2026. Written renewal signed before expiration required for additional work.",
"Maximum compensation: $18,000. Additional work requires written authorization before performance.",
"Scope: monthly inspections and lighting maintenance. Exhibit A contains the work schedule.",
"Authorized by: Jordan Vale, Facilities Director.",
"Signature:",
"Vendor signature: Morgan Reed. Entire Exhibit A is not attached to this copy."]),
"SYN-ORDER":("03_work_order.txt",[
"Work order WO-519, issued November 18, 2026 under AB-240.",
"Approved by: Jordan Vale.",
"Work description: replacement of three control units; estimated amount $1,800.",
"See attached change order CO-106 for authorization. No change order attached to this copy."]),
"SYN-INVOICE":("04_vendor_invoice.txt",[
"Invoice IV-781 dated December 5, 2026, referencing AB-240 and WO-519.",
"Service period: November 21, 2026 through December 3, 2026.",
"Maintenance charges: $17,400. Replacement control units: $2,400. Total: $19,800.",
"Invoice is a demand for payment, not proof that payment was made.",
"Prepared by: Morgan Reed."]),
"SYN-INSPECT":("05_inspection_log.txt",[
"Inspection report IL-302 dated November 25, 2026; AB-240, WO-519.",
"Inspected by: Casey Brook. Three control units replaced; one requires retesting.",
"Service acceptance: [blank]",
"Follow-up inspection report required after retest."]),
"SYN-MAIL":("06_internal_email.txt",[
"Email dated December 7, 2026. From: Casey Brook. To: Jordan Vale.",
"IV-781 exceeds the AB-240 ceiling. Please confirm whether CO-106 was approved and send the signed renewal.",
"Payment approval should be held pending confirmation. The voucher PV-410 is listed in the accounting system.",
"Related follow-up email sent December 9, 2026, referenced but not attached."]),
"SYN-REPLY":("07_custodian_response.txt",[
"Public records response correspondence dated December 14, 2026.",
"Records production sent December 14, 2026: AB-240 contract copy, WO-519 work order, IV-781 invoice, IL-302 inspection log and December 7 email.",
"Accounting references PV-410, but no voucher or proof of settlement is attached.",
"One email is enclosed; the search for additional correspondence remains in progress.",
"Custodian: Riley Stone."]),
"SYN-FOLLOW":("08_follow_up_request.txt",[
"Supplemental records request sent December 16, 2026, seeking CO-106, the renewal, Exhibit A, retest results and the December 9 email.",
"Request received December 17, 2026, according to acknowledgment."]),
}

# Curated fixture, expressly not a live Dify response.
DRAFT="""## 1. Executive Summary
On December 1, 2026, the requester sought six categories of records concerning the fictional Alder Bay Facilities Bureau's waterfront maintenance contract AB-240. The Bureau's December 14 response identified five produced records; it did not include the signed renewal, referenced change order, voucher or settlement evidence. The requester's supplemental request on December 16 targeted additional records identified in the production. ([Source: SYN-REQUEST | Locator: line:1]; [Source: SYN-REPLY | Locator: line:2]; [Source: SYN-FOLLOW | Locator: line:1])

**The principal discrepancy is the relationship between the contract ceiling and the vendor's invoice.** The contract specifies a maximum of $18,000 and requires written authorization for additional work. Invoice IV-781 claims $19,800, or $1,800 above that ceiling. The work order estimated $1,800 for replacement units, but the invoice charges $2,400 for those units, a further $600 difference from the estimate. The work order refers to change order CO-106, which is not enclosed. These circumstances warrant obtaining the actual authorization and any revised compensation ceiling; they do not establish that the excess amount was unauthorized or paid. ([Source: SYN-CONTRACT | Locator: line:3]; [Source: SYN-ORDER | Locator: line:3]; [Source: SYN-ORDER | Locator: line:4]; [Source: SYN-INVOICE | Locator: line:3])

**The service period also warrants examination.** The contract states that it expires November 30, 2026 and requires a written renewal before additional work. The invoice claims services through December 3. The produced records contain no signed renewal; the December 7 email asks for one. Possible explanations include an unproduced renewal, a different written authorization, imprecise invoice dates, or work performed after expiration without an extension. The present record does not resolve which occurred. ([Source: SYN-CONTRACT | Locator: line:2]; [Source: SYN-INVOICE | Locator: line:2]; [Source: SYN-MAIL | Locator: line:2])

Finally, the payment voucher is identified only by reference. No settlement evidence has been supplied; the December 7 email expressly recommends holding approval. A demand for payment is not evidence of actual payment. ([Source: SYN-INVOICE | Locator: line:4]; [Source: SYN-MAIL | Locator: line:3]; [Source: SYN-REPLY | Locator: line:3])

## 2. Statement of Facts and Record Context
### A. Contract and work order
The agreement was effective June 1, 2026. It contemplated monthly inspections and lighting maintenance, with the work schedule set out in Exhibit A. The supplied copy does not include Exhibit A, and the agency signature field is blank in the extracted text. The vendor signature is identified as Morgan Reed. Although the text identifies the official authorizing the agreement, the supplied copy does not establish complete execution. ([Source: SYN-CONTRACT | Locator: line:2]; [Source: SYN-CONTRACT | Locator: line:4]; [Source: SYN-CONTRACT | Locator: line:5]; [Source: SYN-CONTRACT | Locator: line:6]; [Source: SYN-CONTRACT | Locator: line:7])

On November 18, work order WO-519 references the contract and estimates $1,800 to replace three units. Jordan Vale is listed as the approving official. The source refers to change order CO-106 without supplying it. A work order is relevant evidence of the proposed work and approval; it does not itself establish that the contract ceiling was amended. ([Source: SYN-ORDER | Locator: line:1]; [Source: SYN-ORDER | Locator: line:2]; [Source: SYN-ORDER | Locator: line:3]; [Source: SYN-ORDER | Locator: line:4])

### B. Performance, billing and payment
The November 25 inspection log records replacement of three control units, with one requiring retesting. The service-acceptance field is blank. The invoice subsequently claims $19,800, including $2,400 for replacement units. The discrepancy is not necessarily improper: an estimate may have been revised. The relevant inquiry is whether a revised authorization and final acceptance exist, and whether they support the invoiced work. ([Source: SYN-INSPECT | Locator: line:1]; [Source: SYN-INSPECT | Locator: line:2]; [Source: SYN-INSPECT | Locator: line:3]; [Source: SYN-INVOICE | Locator: line:3])

On December 7 the inspector's email flagged the contract ceiling, requested authorization and a signed renewal, and recommended holding payment. The December 14 custodian response refers to the voucher but does not produce it. The available sources do not establish whether approval was withheld, later granted or whether funds were disbursed. ([Source: SYN-MAIL | Locator: line:2]; [Source: SYN-MAIL | Locator: line:3]; [Source: SYN-REPLY | Locator: line:3])

## 3. Supplied Record Inventory
| Source ID | Classification | Contents and relevance |
|---|---|---|
| SYN-REQUEST | Original request | Six numbered requests identify the executed contract, renewals, invoicing, payment, inspection and correspondence. Establishes the scope against which production is assessed. (line:2–line:7) |
| SYN-CONTRACT | Contract copy | Establishes term, $18,000 ceiling, written authorization requirement, scope, approving official and vendor signature. The extracted agency signature field and referenced Exhibit A require follow-up. (line:2–line:7) |
| SYN-ORDER | Work order | Links WO-519 to AB-240; identifies approval, estimated $1,800 charge and CO-106 reference. Does not establish revised contract ceiling. (line:1–line:4) |
| SYN-INVOICE | Invoice | Links IV-781 to AB-240 and WO-519, claims a service period extending past expiration and $19,800 total. Explicitly not a receipt or settlement document. (line:1–line:5) |
| SYN-INSPECT | Inspection log | Documents replacement of three units, unresolved retesting and blank acceptance field. Identifies inspector and need for later report. (line:1–line:4) |
| SYN-MAIL | Internal email | Flags ceiling and renewal concerns, requests change order and signed renewal, recommends payment hold and identifies voucher and subsequent email. (line:1–line:4) |
| SYN-REPLY | Custodian response | Lists supplied records, acknowledges voucher reference without payment evidence, states correspondence search ongoing. (line:1–line:5) |
| SYN-FOLLOW | Supplemental request | Identifies newly discovered records and a stated receipt date. Does not establish subsequent production. (line:1–line:2) |

## 4. Request-by-Request Reconciliation Table
| Request identifier | Requested records | Primary production status | Responsive document identifiers | Established deficiencies | Residual uncertainties or human review requirements | Supporting evidence |
|---|---|---|---|---|---|---|
| 1 | Executed AB-240 with signatures and exhibits | INCOMPLETE RECORD | SYN-CONTRACT | Exhibit A absent; agency signature field appears blank | Obtain complete executed instrument and inspect original signature page | [Source: SYN-REQUEST | Locator: line:2]; [Source: SYN-CONTRACT | Locator: line:6]; [Source: SYN-CONTRACT | Locator: line:7] |
| 2 | Amendments or renewals after November 30 | NOT PRODUCED | Related email SYN-MAIL | No signed renewal or applicable amendment identified | Obtain written extension or confirmation of search; evaluate dates | [Source: SYN-REQUEST | Locator: line:3]; [Source: SYN-MAIL | Locator: line:2] |
| 3 | Invoice, itemization and supporting authorization | PARTIALLY PRODUCED | SYN-INVOICE; SYN-ORDER | CO-106 not attached; itemized invoice and estimate differ | Obtain CO-106 and revised approval or billing support | [Source: SYN-REQUEST | Locator: line:4]; [Source: SYN-ORDER | Locator: line:4]; [Source: SYN-INVOICE | Locator: line:3] |
| 4 | Voucher PV-410 and settlement evidence | REFERENCE ONLY | SYN-REPLY; SYN-MAIL | Voucher and proof of settlement not attached | Obtain voucher, approval history and settlement record or confirm nonpayment | [Source: SYN-REQUEST | Locator: line:5]; [Source: SYN-REPLY | Locator: line:3] |
| 5 | Inspection reports and acceptance | PARTIALLY PRODUCED | SYN-INSPECT | Retest report absent and service acceptance appears blank | Obtain retest documentation and signed final acceptance | [Source: SYN-REQUEST | Locator: line:6]; [Source: SYN-INSPECT | Locator: line:3]; [Source: SYN-INSPECT | Locator: line:4] |
| 6 | All correspondence on discrepancy and renewal | PARTIAL ANSWER | SYN-MAIL; SYN-REPLY | One email produced; December 9 follow-up referenced; search ongoing | Obtain remaining search results, attachments and related messages | [Source: SYN-REQUEST | Locator: line:7]; [Source: SYN-MAIL | Locator: line:4]; [Source: SYN-REPLY | Locator: line:4] |

## 5. Recommended Follow-Up
1. Obtain the complete executed AB-240 contract, including Exhibit A and all agency signatures, as requested.
2. Obtain any amendment, signed renewal, purchase authorization or change order CO-106 and confirm its approval date and amended financial limit.
3. Obtain the itemized basis for the $2,400 replacement charge, including revised estimates and approval. Compare against the stated contract limit.
4. Obtain the original voucher PV-410, approval records and any corresponding disbursement or settlement record. If no payment was authorized or made, request confirmation and associated records.
5. Obtain final service acceptance and the retest report; verify whether maintenance work was performed and accepted after November 30.
6. Obtain the December 9 follow-up email and its attachments, plus the remainder of the responsive correspondence search.
These follow-up items derive respectively from the gaps identified in the six reconciliation rows above. No conclusion concerning legal compliance or misconduct is made.
END OF LEXAUDIT REPORT"""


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
        role="request" if sid in ("SYN-REQUEST","SYN-FOLLOW") else "correspondence" if sid in ("SYN-MAIL","SYN-REPLY") else "production"
        documents.append({"id":sid,"path":name,"status":"complete","role":role})
        (requests if role=="request" else production).extend(Evidence(sid,"line:"+str(i),line) for i,line in enumerate(lines,1))
    manifest={"documents":documents,"request_sources":[{"source_id":e.source_id,"locator":e.locator} for e in requests],"production_units":len(production),"planned_units":len(production),
        "production_ids_without_text":[],"unassigned_ids":[],"extraction_issues":[],"request_ids_without_text":[],"unindexed_uploads":[]}
    ledger=reconcile_ledger({"manifest":manifest,"batches":[production]},[{"batch_id":fingerprint(production),"status":"succeeded","report":DRAFT}])
    ledger.update(illustrative_preview=True,global_status="FICTIONAL ILLUSTRATIVE DRAFT - NOT LIVE AI",global_report_candidate=DRAFT)
    ledger["report_coverage"]=build_coverage(ledger)
    ledger["citation_review"]=verify_report_references(DRAFT,requests+production,{d["id"]:d["path"] for d in documents})
    ledger["status_consistency_review"]=review_statuses(DRAFT)
    ledger["production_gap_review"]=production_gaps(DRAFT)
    ledger["evidence_relationships"]=relationships(requests,production)
    ledger["discovery_inventory"]=discover(production)
    ledger["event_timelines"]=timelines(requests,production,manifest)
    ledger["temporal_obligations_screen"]=screen_temporal_obligations(requests,production)
    ledger["louisiana_statutory_screen"]=screen(requests,production)
    # Source texts here are illustrative records, not a user's uploaded documents.
    ledger["fictional_source_records"]=[{"id":sid,"file":name,"lines":lines} for sid,(name,lines) in RECORDS.items()]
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
                    (records/name).write_text("\n".join(lines),encoding="utf-8")
                    db.execute("INSERT INTO documents VALUES(?,?,?,1)",(sid,name,"complete"))
                    for n,line in enumerate(lines,1):db.execute("INSERT INTO units(doc_id,locator,text,status,method) VALUES(?,?,?,?,?)",(sid,f"line:{n}",line,"ok","native"))
            return create_html(demo_ledger(),dbpath,records)
    if kind not in ("docx","pdf","md","xlsx"):raise ValueError("Unsupported fictional export")
    return export(demo_ledger(),kind)
